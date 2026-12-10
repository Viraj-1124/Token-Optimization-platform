"""Explainable contextual epsilon-greedy controller over existing Layer 1/2 strategies."""
import random
import re
import uuid
import hashlib
from time import perf_counter
from .context_optimizer import ContextItem, CRITICAL_RE, optimize_context
from .memory import compact_memory
from .metrics import compare, token_count
from .rules import apply_rules
from .strategy import classify
from .evaluation import evaluate
from .workflow import route_model, recommend_workflow
from .adaptive_store import record_experiment, stats_for
from .skills import skill_for

DEFAULT_REWARD = {"token_reduction": .25, "quality": .25, "accuracy": .25,
                  "latency": .10, "api_cost": .05, "constraint_preservation": .10}
LATENCY_TARGET_MS = 2000.0
CONTEXT_BENCHMARK_MATURITY = 3

ACTION_LABELS = {
    "baseline": "Keep original prompt and context",
    "prompt_rules": "Layer 1 safe prompt rules",
    "context_conservative": "Layer 2 conservative context pruning",
    "context_relevance": "Layer 2 relevance-ranked pruning",
    "context_recent": "Layer 2 recency-ranked pruning",
    "prompt_context": "Layer 1 rules + conservative context pruning",
    "context_memory": "Layer 2 extractive conversation memory",
    "combined_memory": "Layer 1 rules + Layer 2 pruning + extractive memory",
}
RISK_RE = re.compile(r"\b(medical|legal|financial|security|safety|emergency|dosage|diagnos|compliance|audit)\b", re.I)
COMPLEX_RE = re.compile(r"\b(compare|analy[sz]e|research|evaluate|implement|prove|design|multiple|several|step-by-step)\b", re.I)


def analyze_state(task: str, prompt: str, items: list[ContextItem]) -> dict:
    category = classify(task + " " + prompt)
    terms = len(re.findall(r"\w+", task + " " + prompt))
    critical = bool(CRITICAL_RE.search(task + " " + prompt)) or any(CRITICAL_RE.search(x.content) for x in items)
    risk = "high" if RISK_RE.search(task + " " + prompt) else "standard"
    complexity = "high" if terms > 100 or len(COMPLEX_RE.findall(task + " " + prompt)) >= 2 else "medium" if terms > 35 or COMPLEX_RE.search(task + " " + prompt) else "low"
    context_size = sum(len(x.content) for x in items)
    context_bucket = "large" if context_size > 6000 else "medium" if context_size > 1200 else "small"
    context_key = f"{category}|{complexity}|{risk}|{context_bucket}"
    return {"category": category, "complexity": complexity, "risk": risk, "critical_constraints_detected": critical,
            "prompt_tokens": token_count(prompt)[0], "context_characters": context_size,
            "context_bucket": context_bucket, "context_key": context_key}


def _context_text(items: list[ContextItem]) -> str:
    return "\n".join(f"[{x.role}/{x.kind}] {x.content}" for x in items)


def _transform(action: str, task: str, prompt: str, items: list[ContextItem]) -> dict:
    out_prompt, changes, warnings = prompt, [], []
    out_items, memory, context_strategy = list(items), None, "none"
    if action in {"prompt_rules", "prompt_context", "combined_memory"}:
        out_prompt, changes, warnings = apply_rules(prompt)
    if action in {"context_conservative", "prompt_context", "combined_memory"}:
        context_strategy = "conservative"
    elif action == "context_relevance":
        context_strategy = "relevance"
    elif action == "context_recent":
        context_strategy = "recent"
    if context_strategy != "none":
        result = optimize_context(task, items, context_strategy)
        out_items = [ContextItem(**row) for row in result["items"]]
    if action in {"context_memory", "combined_memory"}:
        memory = compact_memory(task, out_items)
        out_items = [ContextItem(role="system", kind="memory", content=memory["memory"])] if memory["memory"] else []
    before = prompt + ("\n" + _context_text(items) if items else "")
    after = out_prompt + ("\n" + _context_text(out_items) if out_items else "")
    token_metrics = compare(before, after)
    check = evaluate(before, after)
    return {"prompt": out_prompt, "items": out_items, "memory": memory,
            "prompt_changes": changes, "warnings": warnings, "context_strategy": context_strategy,
            "tokens": token_metrics, "constraint_check": check,
            "eligible": check["constraint_preservation"] == "pass",
            "estimated_quality": None,
            "limitation": "No model output was generated; quality and accuracy are unknown."}


def _reward_stats(stats: dict, action: str) -> dict:
    return stats.get(action, {"effective_count": 0, "mean_reward": None, "benchmark_feedback": 0,
                              "subjective_feedback": 0, "failure_rate": 0})


def decide(task: str, prompt: str, items: list[ContextItem], *, policy: str = "adaptive_bandit",
           epsilon: float = .12, allow_exploration: bool = True, allow_context_pruning: bool = True,
           persist_inputs: bool = False, reward_config: dict | None = None,
           random_seed: int | None = None, dataset_id: str | None = None,
           sample_id: str | None = None, model_profiles: list[dict] | None = None,
           quality_requirement: float = .8) -> dict:
    started = perf_counter()
    fixed_action = policy.partition(":")[2] if policy.startswith("fixed_action:") else None
    if policy not in {"adaptive_bandit", "fixed_rules", "layer2"} and fixed_action not in ACTION_LABELS:
        policy = "adaptive_bandit"
        fixed_action = None
    epsilon = min(0.5, max(0.0, epsilon))
    state = analyze_state(task, prompt, items)
    considered = ["baseline", "prompt_rules"]
    if allow_context_pruning:
        considered += ["context_conservative", "context_relevance", "context_recent", "prompt_context", "context_memory", "combined_memory"]
    candidates = {name: _transform(name, task, prompt, items) for name in considered}
    context_stats = stats_for(state["context_key"])
    skill = skill_for(state["category"])
    alternatives = []
    eligible = []
    for action in considered:
        candidate = candidates[action]
        stats = _reward_stats(context_stats, action)
        prior = .35
        effective_n = stats["effective_count"]
        observed_mean = stats["mean_reward"] if stats["mean_reward"] is not None else prior
        posterior = ((observed_mean * effective_n) + prior * 2) / (effective_n + 2)
        failure_rate = stats.get("failure_rate", 0)
        needs_context_evidence = action not in {"baseline", "prompt_rules"}
        benchmark_count = stats.get("benchmark_feedback", 0)
        mature = not needs_context_evidence or benchmark_count >= CONTEXT_BENCHMARK_MATURITY
        safe = candidate["eligible"] and mature and (failure_rate <= .25 or action in {"baseline", "prompt_rules"})
        risk_allowed = state["risk"] != "high" or action in {"baseline", "prompt_rules", "context_conservative", "prompt_context"}
        safe = safe and risk_allowed
        estimated_savings = candidate["tokens"]["saved_tokens"]
        bonus = min(.10, max(0, candidate["tokens"]["savings_percent"]) / 100 * .10)
        skill_bonus = .04 if action in skill["preferred_actions"] else 0
        score = min(1.0, posterior + bonus + skill_bonus)
        if safe:
            eligible.append(action)
        alternatives.append({"action": action, "label": ACTION_LABELS[action], "eligible": safe,
                             "predicted_token_savings": estimated_savings,
                             "predicted_savings_percent": candidate["tokens"]["savings_percent"],
                             "expected_reward": round(score, 4), "posterior_reward": round(posterior, 4),
                             "skill_prior_bonus": skill_bonus,
                             "effective_feedback_count": effective_n, "observed_failure_rate": failure_rate,
                             "reason": "critical-constraint or reliability gate" if not candidate["eligible"] else
                                      "high-risk task permits only conservative strategies" if not risk_allowed else
                                      f"requires {CONTEXT_BENCHMARK_MATURITY} paired benchmark feedback samples" if not mature else
                                      "repeated feedback failures exceed safety threshold" if failure_rate > .25 else
                                      "eligible for policy selection"})
    seed = random_seed if random_seed is not None else random.SystemRandom().getrandbits(32)
    rng = random.Random(seed)
    if fixed_action:
        selected = fixed_action if candidates[fixed_action]["eligible"] else "baseline"
        selection = "fixed" if selected == fixed_action else "fixed_blocked_by_constraints"
    elif policy == "fixed_rules":
        selected, selection = "prompt_rules", "fixed"
    elif policy == "layer2":
        fixed_action = "combined_memory" if allow_context_pruning else "prompt_rules"
        if candidates[fixed_action]["eligible"]:
            selected, selection = fixed_action, "fixed"
        else:
            selected, selection = "baseline", "fixed_blocked_by_constraints"
    else:
        best = max(eligible, key=lambda a: (next(x["expected_reward"] for x in alternatives if x["action"] == a),
                                            candidates[a]["tokens"]["saved_tokens"], a)) if eligible else "baseline"
        potential = max((candidates[a]["tokens"]["saved_tokens"] for a in eligible), default=0)
        potential_percent = max((candidates[a]["tokens"]["savings_percent"] for a in eligible), default=0)
        if potential < 2 or potential_percent < .5:
            selected, selection = "baseline", "no-op"
        elif allow_exploration and state["risk"] != "high" and epsilon > 0 and len(eligible) > 1 and rng.random() < epsilon:
            selected = rng.choice(eligible)
            selection = "explored"
        else:
            selected, selection = best, "exploited"
    if selected not in candidates:
        selected = "baseline"
    if not candidates[selected]["eligible"]:
        selected, selection = "baseline", "fixed_blocked_by_constraints"
    chosen = candidates[selected]
    actual_metrics = dict(chosen["tokens"])
    applied_epsilon = epsilon if selection in {"explored", "exploited"} else 0.0
    selected_info = next(x for x in alternatives if x["action"] == selected)
    routing = route_model(task, model_profiles or [], quality_requirement, actual_metrics["optimized_tokens"])
    workflow = recommend_workflow(task)
    experiment_id = str(uuid.uuid4())
    decision = {"selected_action": selected, "selected_label": ACTION_LABELS[selected],
                "selection_mode": selection, "reason": "No measured token benefit; retained original inputs." if selection == "no-op" else
                "Exploration sample from the safe action set." if selection == "explored" else
                "Highest contextual expected reward among safe candidates." if selection == "exploited" else
                "Selected technique failed the static constraint guard; fell back to baseline." if selection == "fixed_blocked_by_constraints" else "Fixed policy comparison arm.",
                "expected_token_savings": selected_info["predicted_token_savings"],
                "alternatives": alternatives, "state": state,
                "adaptive_skill": skill,
                "reward_config": reward_config or DEFAULT_REWARD,
                "selection_details": {"policy": policy, "epsilon": applied_epsilon,
                                      "random_seed": seed,
                                      "exploration_allowed": allow_exploration and state["risk"] != "high",
                                      "context_strategy_maturity_samples": CONTEXT_BENCHMARK_MATURITY,
                                      "contextual_arm_statistics": context_stats,
                                      "fallback_action": "baseline if benchmark/user feedback reports quality failure"},
                "model_routing": routing, "workflow": workflow,
                "benchmark": {"dataset_id": dataset_id, "sample_id": sample_id} if dataset_id and sample_id else None,
                "model_adapter_configured": False,
                "expected_cost_savings": round(max(0, actual_metrics["original_tokens"]-actual_metrics["optimized_tokens"]) * routing["selected_model"]["input_cost_per_million"] / 1_000_000, 8)
                    if routing.get("selected_model") and routing["selected_model"].get("input_cost_per_million") is not None else None,
                "quality_status": "not measured; no model output was generated"}
    metrics = {**actual_metrics, "actual_token_savings": actual_metrics["saved_tokens"],
               "actual_savings_percent": actual_metrics["savings_percent"],
               "constraint_preservation": chosen["constraint_check"]["constraint_preservation"],
               "quality": None, "accuracy": None, "optimizer_latency_ms": round((perf_counter()-started)*1000, 3),
               "model_latency_ms": None, "api_cost_usd": None}
    if routing.get("selected_model") and routing["selected_model"].get("input_cost_per_million") is not None:
        price = routing["selected_model"]["input_cost_per_million"]
        metrics["estimated_input_cost_before_usd"] = round(metrics["original_tokens"]*price/1_000_000, 8)
        metrics["estimated_input_cost_after_usd"] = round(metrics["optimized_tokens"]*price/1_000_000, 8)
        metrics["estimated_input_cost_savings_usd"] = decision["expected_cost_savings"]
    record_experiment({"id": experiment_id, "category": state["category"], "state": state,
                       "action": selected, "policy": policy, "selection": selection,
                       "epsilon": applied_epsilon, "decision": decision,
                       "metrics": metrics,
                       "content": {"task": task, "prompt": prompt, "items": [x.__dict__ for x in items]} if persist_inputs else None})
    return {"experiment_id": experiment_id, "policy": policy, "decision": decision,
            "optimized_prompt": chosen["prompt"], "optimized_context": [x.__dict__ for x in chosen["items"]],
            "memory": chosen["memory"]["memory"] if chosen["memory"] else None,
            "fallback": {"action": "baseline", "prompt": prompt, "context": [x.__dict__ for x in items]} if selected != "baseline" else None,
            "prompt_changes": chosen["prompt_changes"], "warnings": chosen["warnings"],
            "metrics": metrics, "constraint_check": chosen["constraint_check"],
            "quality": {"score": None, "status": "not measured", "note": chosen["limitation"]},
            "reproducibility": {"inputs_stored": persist_inputs, "content_hash": hashlib.sha256(
                (task + "\0" + prompt + "\0" + _context_text(items)).encode()).hexdigest(),
                "feedback_can_be_submitted": True}}


def calculate_reward(metrics: dict, feedback: dict, config: dict | None = None) -> dict:
    weights = {**DEFAULT_REWARD, **(config or {})}
    values = {"token_reduction": min(1.0, max(0.0, metrics["savings_percent"] / 100))}
    if feedback.get("benchmark_quality") is not None:
        values["quality"] = feedback["benchmark_quality"]
    elif feedback.get("quality_rating") is not None and feedback.get("task_satisfied") is not None:
        values["quality"] = .75 * ((feedback["quality_rating"] - 1) / 4) + .25 * (1.0 if feedback["task_satisfied"] else 0.0)
    elif feedback.get("quality_rating") is not None:
        values["quality"] = (feedback["quality_rating"] - 1) / 4
    elif feedback.get("task_satisfied") is not None:
        values["quality"] = 1.0 if feedback["task_satisfied"] else 0.0
    if feedback.get("accuracy_score") is not None:
        values["accuracy"] = feedback["accuracy_score"]
    if feedback.get("actual_latency_ms") is not None:
        values["latency"] = max(0.0, min(1.0, 1 - feedback["actual_latency_ms"] / LATENCY_TARGET_MS))
    if feedback.get("baseline_cost_usd") and feedback.get("actual_cost_usd") is not None:
        values["api_cost"] = max(0.0, min(1.0, (feedback["baseline_cost_usd"] - feedback["actual_cost_usd"]) / max(feedback["baseline_cost_usd"], 1e-12)))
    preserved = not feedback.get("constraint_violation", False) and metrics["constraint_preservation"] == "pass"
    values["constraint_preservation"] = 1.0 if preserved else 0.0
    denominator = sum(weights[k] for k in values)
    raw = sum(weights[k] * values[k] for k in values) / denominator if denominator else 0.0
    expansion = metrics.get("optimized_tokens", metrics.get("original_tokens", 0)) > metrics.get("original_tokens", 0)
    penalty = .75 if feedback.get("constraint_violation") else .5 if feedback.get("accuracy_score") is not None and feedback["accuracy_score"] < .5 else .25 if feedback.get("task_satisfied") is False else .10 if expansion else 0.0
    reward = max(0.0, min(1.0, raw - penalty))
    return {"reward": round(reward, 4), "components": values, "weights_used": {k: weights[k] for k in values},
            "missing_components": [k for k in weights if k not in values], "penalty": penalty,
            "formula": "weighted mean of observed [0,1] signals (weights renormalized for missing data) minus failure/expansion penalty; clamp to [0,1]",
            "evidence_confidence": "benchmark" if feedback["source"] == "benchmark" else "subjective-user-feedback",
            "correctness_note": "A user rating is a quality signal, not ground-truth correctness. Accuracy is only recorded from benchmark feedback."}
