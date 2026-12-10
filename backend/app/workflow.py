"""Deterministic workflow and model-routing recommendations (no provider calls)."""
import re


def recommend_workflow(task: str) -> dict:
    words = re.findall(r"\w+", task)
    sequential = bool(re.search(r"\b(then|after that|based on|once .* then|first .* then)\b", task, re.I))
    complex_markers = len(re.findall(r"\b(compare|analy[sz]e|research|evaluate|plan|implement|test|multiple|several)\b", task, re.I))
    calls_before = max(1, min(5, 1 + complex_markers + (1 if sequential else 0)))
    calls_after = 1 if len(words) < 45 or complex_markers < 2 else (2 if sequential else 1)
    level = "small" if len(words) < 35 and complex_markers == 0 else "medium" if len(words) < 100 else "high"
    return {"complexity": level, "calls_before_estimate": calls_before, "calls_after_estimate": calls_after,
            "workflow": "single-pass" if calls_after == 1 else "sequential steps only where dependency is explicit",
            "parallel_groups": [], "note": "Call counts are heuristic workflow estimates. No LLM calls are executed or claimed to be avoided."}


def recommend_model(task: str) -> dict:
    words = re.findall(r"\w+", task)
    high_risk = bool(re.search(r"\b(legal|medical|security|financial|safety|audit|prove|formal)\b", task, re.I))
    complexity = len(words) > 100 or len(re.findall(r"\b(implement|compare|analy[sz]e|research|evaluate|reason)\b", task, re.I)) >= 2
    tier = "high-capability" if high_risk or complexity else "low-cost"
    return {"recommended_tier": tier, "fallback_tier": "high-capability" if tier == "low-cost" else None,
            "reason": "Risk-sensitive task" if high_risk else "Task length/operation complexity" if complexity else "Short, routine task",
            "provider": None, "estimated_cost": None,
            "note": "Routing is advisory only until model adapters, prices, and quality feedback are configured."}


def route_model(task: str, profiles: list[dict], quality_requirement: float,
                input_tokens: int) -> dict:
    """Select configured provider-independent profiles; never makes a model call."""
    base = recommend_model(task)
    preferred = base["recommended_tier"]
    fallback_tier = base["fallback_tier"]
    suitable = [p for p in profiles if p.get("quality_score") is not None and p["quality_score"] >= quality_requirement]
    pool = [p for p in suitable if p["tier"] == preferred]
    upgraded = False
    if not pool and preferred == "low-cost":
        pool = [p for p in suitable if p["tier"] == "high-capability"]
        upgraded = bool(pool)
    if not pool:
        return {**base, "selected_model": None, "fallback_model": None,
                "quality_requirement": quality_requirement,
                "eligible_model_count": 0,
                "selection_reason": "No configured profile satisfies the quality floor; no model is selected.",
                "note": "No configured model profile meets the requested quality floor. No provider call was made."}
    costs = [p["input_cost_per_million"] * input_tokens / 1_000_000 for p in pool if p.get("input_cost_per_million") is not None]
    max_cost = max(costs, default=0)
    def route_score(profile):
        cost = profile.get("input_cost_per_million")
        latency = profile.get("p50_latency_ms")
        cost_score = min(1, cost * input_tokens / 1_000_000 / max_cost) if cost is not None and max_cost else 1
        latency_score = min(1, latency / 2000) if latency is not None else 1
        return (.5 * cost_score + .5 * latency_score, profile["model_id"])
    selected = min(pool, key=route_score)
    fallback = min((p for p in suitable if p["tier"] == fallback_tier and p["model_id"] != selected["model_id"]),
                   key=lambda p: p.get("input_cost_per_million") if p.get("input_cost_per_million") is not None else 1e9,
                   default=None)
    price = selected.get("input_cost_per_million")
    return {**base, "recommended_tier": selected["tier"],
            "selected_model": {"model_id": selected["model_id"], "provider": selected.get("provider"),
                               "tier": selected["tier"], "quality_score": selected["quality_score"],
                               "p50_latency_ms": selected.get("p50_latency_ms"),
                               "input_cost_per_million": selected.get("input_cost_per_million")},
            "fallback_model": {"model_id": fallback["model_id"], "provider": fallback.get("provider"), "tier": fallback["tier"]} if fallback else None,
            "quality_requirement": quality_requirement,
            "eligible_model_count": len(suitable),
            "selection_reason": "Low-cost tier did not meet the quality floor; selected a qualifying high-capability profile." if upgraded else
                               f"Selected the preferred {selected['tier']} tier using equal normalized input-cost and p50-latency weights.",
            "estimated_input_cost_usd": round(input_tokens * price / 1_000_000, 8) if price is not None else None,
            "estimated_input_tokens": input_tokens, "upgraded_for_quality_floor": upgraded,
            "note": "Provider-independent route recommendation only. Cost covers input tokens only; no model call or output-token charge is included."}
