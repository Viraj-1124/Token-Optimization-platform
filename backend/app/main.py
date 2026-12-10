from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from time import perf_counter
from .context_optimizer import ContextItem, optimize_context
from .memory import compact_memory
from .cache import get_exact, put, key_for, similar_queries, cache_stats, response_key, get_response, put_response, clear_cache
from .workflow import recommend_workflow, recommend_model
from .strategy import classify, select_strategy
from .rules import apply_rules
from .metrics import compare, blast_radius
from .evaluation import evaluate
from .adaptive import decide as adaptive_decide, calculate_reward, DEFAULT_REWARD, ACTION_LABELS
from .adaptive_store import dashboard as adaptive_dashboard, experiment as get_experiment, update_feedback

app = FastAPI(title="Adaptive LLM Token Optimization Platform", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])


class OptimizeRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=50000)


class ContextItemRequest(BaseModel):
    role: str = "user"
    content: str = Field(min_length=1, max_length=50000)
    kind: str = "conversation"
    timestamp: str | None = None


class Layer2Request(BaseModel):
    task: str = Field(min_length=1, max_length=5000)
    items: list[ContextItemRequest] = Field(default_factory=list, max_length=500)
    strategy: str = "conservative"
    max_items: int = Field(default=16, ge=1, le=100)
    enable_pruning: bool = True
    enable_memory: bool = True
    enable_cache: bool = True
    enable_workflow: bool = True
    enable_routing: bool = True


class LLMCacheRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=50000)
    context: str = Field(default="", max_length=200000)
    model: str = Field(min_length=1, max_length=200)
    namespace: str = Field(default="local", min_length=1, max_length=200)
    parameters: dict = Field(default_factory=dict)


class LLMCacheStoreRequest(LLMCacheRequest):
    response: str | dict | list = Field(max_length=200000)


class ModelProfileRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=200)
    provider: str | None = Field(default=None, max_length=200)
    tier: Literal["low-cost", "high-capability"]
    quality_score: float = Field(ge=0, le=1)
    input_cost_per_million: float | None = Field(default=None, ge=0)
    p50_latency_ms: float | None = Field(default=None, ge=0)


class AdaptiveRequest(BaseModel):
    task: str = Field(min_length=1, max_length=5000)
    prompt: str = Field(min_length=1, max_length=50000)
    context: list[ContextItemRequest] = Field(default_factory=list, max_length=500)
    policy: Literal["adaptive_bandit", "fixed_rules", "layer2"] = "adaptive_bandit"
    epsilon: float = Field(default=.12, ge=0, le=.5)
    allow_exploration: bool = True
    allow_context_pruning: bool = True
    persist_inputs: bool = False
    random_seed: int | None = None
    reward_config: dict[str, float] | None = None
    model_profiles: list[ModelProfileRequest] = Field(default_factory=list, max_length=32)
    quality_requirement: float = Field(default=.8, ge=0, le=1)

    @model_validator(mode="after")
    def valid_reward_config(self):
        if self.reward_config is not None:
            if set(self.reward_config) - set(DEFAULT_REWARD) or any(v < 0 for v in self.reward_config.values()) or sum(self.reward_config.values()) <= 0:
                raise ValueError("reward_config must contain known nonnegative weights with a positive sum")
        return self


class AdaptiveFeedbackRequest(BaseModel):
    experiment_id: str
    source: Literal["user", "benchmark"]
    quality_rating: int | None = Field(default=None, ge=1, le=5)
    task_satisfied: bool | None = None
    benchmark_id: str | None = None
    sample_id: str | None = None
    benchmark_quality: float | None = Field(default=None, ge=0, le=1)
    accuracy_score: float | None = Field(default=None, ge=0, le=1)
    constraint_violation: bool | None = None
    actual_latency_ms: float | None = Field(default=None, ge=0)
    actual_cost_usd: float | None = Field(default=None, ge=0)
    baseline_cost_usd: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_evidence(self):
        if self.source == "user":
            if self.quality_rating is None and self.task_satisfied is None:
                raise ValueError("user feedback requires quality_rating or task_satisfied")
            if self.accuracy_score is not None or self.benchmark_quality is not None:
                raise ValueError("user feedback cannot submit benchmark accuracy or quality scores")
        else:
            if not self.benchmark_id or not self.sample_id or self.accuracy_score is None or self.benchmark_quality is None or self.constraint_violation is None:
                raise ValueError("benchmark feedback requires matching IDs, benchmark_quality, accuracy_score and constraint_violation")
            if self.quality_rating is not None or self.task_satisfied is not None:
                raise ValueError("benchmark feedback uses benchmark scores; submit subjective ratings with source=user")
        return self


class BenchmarkSample(BaseModel):
    sample_id: str = Field(min_length=1, max_length=200)
    task: str = Field(min_length=1, max_length=5000)
    prompt: str = Field(min_length=1, max_length=50000)
    context: list[ContextItemRequest] = Field(default_factory=list, max_length=500)


class BenchmarkCompareRequest(BaseModel):
    dataset_id: str = Field(min_length=1, max_length=200)
    samples: list[BenchmarkSample] = Field(min_length=1, max_length=200)
    random_seed: int = 2401
    persist_inputs: bool = False
    model_profiles: list[ModelProfileRequest] = Field(default_factory=list, max_length=32)
    quality_requirement: float = Field(default=.8, ge=0, le=1)

    @model_validator(mode="after")
    def unique_samples(self):
        ids = [sample.sample_id for sample in self.samples]
        if len(ids) != len(set(ids)):
            raise ValueError("sample_id values must be unique within a benchmark request")
        return self


@app.get("/api/health")
def health():
    return {"status": "ok", "version": app.version}


@app.post("/api/optimize")
def optimize_prompt(request: OptimizeRequest):
    optimized, changes, warnings = apply_rules(request.prompt)
    category = classify(request.prompt)
    return {
        "original": request.prompt,
        "optimized": optimized,
        "category": category,
        "strategy": select_strategy(category),
        "changes": changes,
        "warnings": warnings,
        "tokens": compare(request.prompt, optimized),
        "blast_radius": blast_radius(request.prompt, optimized),
        "evaluation": evaluate(request.prompt, optimized),
    }


@app.post("/api/layer2/optimize")
def optimize_layer2(request: Layer2Request):
    start = perf_counter()
    items = [ContextItem(**item.model_dump()) for item in request.items]
    fingerprint = {"task": request.task, "items": [item.model_dump() for item in request.items],
                   "strategy": request.strategy, "max_items": request.max_items,
                   "enable_pruning": request.enable_pruning, "enable_memory": request.enable_memory,
                   "enable_workflow": request.enable_workflow, "enable_routing": request.enable_routing}
    cache_key = key_for(fingerprint)
    if request.enable_cache:
        cached = get_exact(cache_key)
        if cached:
            cached.pop("cache_query", None)
            cached["cache"] = {"hit": True, "kind": "exact", "note": "Reused deterministic local analysis; no LLM request was made or avoided."}
            cached["latency_ms"] = round((perf_counter() - start) * 1000, 2)
            cached["cache_stats"] = cache_stats()
            return cached

    context = optimize_context(request.task, items, request.strategy, request.max_items)
    if not request.enable_pruning:
        context.update({"items": [x.__dict__ for x in items], "optimized_tokens": context["original_tokens"],
                        "tokens_saved": 0, "savings_percent": 0, "strategy": "disabled", "reasons": [],
                        "removed_indices": [], "note": "Context pruning disabled; original context retained."})
    memory = compact_memory(request.task, items) if request.enable_memory else {"memory": "", "method": "disabled", "sentences_kept": 0, "sentences_seen": 0, "tokens_saved": 0, "original_tokens": 0, "memory_tokens": 0, "note": "Memory compression disabled."}
    result = {"context": context, "memory": memory,
              "workflow": recommend_workflow(request.task) if request.enable_workflow else {"workflow": "disabled", "calls_before_estimate": None, "calls_after_estimate": None, "note": "Workflow optimization disabled."},
              "model_routing": recommend_model(request.task) if request.enable_routing else {"recommended_tier": "disabled", "reason": "Model routing disabled.", "note": "No routing recommendation created."},
              "semantic_candidates": similar_queries(request.task) if request.enable_cache else [],
              "cache": {"hit": False, "kind": "miss", "note": "Exact-key local analysis cache. Semantic matches are suggestions only."},
              "cache_stats": cache_stats(),
              "latency_ms": round((perf_counter() - start) * 1000, 2),
              "llm_calls": {"executed": 0, "avoided_by_cache": 0}}
    if request.enable_cache:
        stored = dict(result)
        stored["cache_query"] = request.task
        put(cache_key, stored)
    return result


@app.get("/api/layer2/cache")
def layer2_cache_stats():
    return cache_stats()


@app.delete("/api/layer2/cache")
def layer2_clear_cache():
    return clear_cache()


@app.post("/api/layer2/cache/responses/lookup")
def lookup_llm_response(request: LLMCacheRequest):
    key = response_key(request.prompt, request.context, request.model, {**request.parameters, "namespace": request.namespace})
    response = get_response(key)
    return {"hit": response is not None, "response": response,
            "cache_key": key, "eligible_to_skip_llm_call": response is not None,
            "note": "Exact match includes prompt, full supplied context, model and generation parameters. Call this before the model adapter."}


@app.post("/api/layer2/cache/responses/store")
def store_llm_response(request: LLMCacheStoreRequest):
    key = response_key(request.prompt, request.context, request.model, {**request.parameters, "namespace": request.namespace})
    put_response(key, request.prompt, request.response)
    return {"stored": True, "cache_key": key, "match_policy": "exact request only"}


@app.post("/api/adaptive/optimize")
def adaptive_optimize(request: AdaptiveRequest):
    items = [ContextItem(**item.model_dump()) for item in request.context]
    return adaptive_decide(request.task, request.prompt, items, policy=request.policy,
                           epsilon=request.epsilon, allow_exploration=request.allow_exploration,
                           allow_context_pruning=request.allow_context_pruning,
                           persist_inputs=request.persist_inputs, reward_config=request.reward_config,
                           random_seed=request.random_seed,
                           model_profiles=[p.model_dump() for p in request.model_profiles],
                           quality_requirement=request.quality_requirement)


@app.post("/api/adaptive/feedback")
def adaptive_feedback(request: AdaptiveFeedbackRequest):
    experiment = get_experiment(request.experiment_id)
    if experiment is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Experiment not found")
    if request.source == "benchmark":
        ref = experiment["decision"].get("benchmark") or {}
        if ref.get("dataset_id") != request.benchmark_id or ref.get("sample_id") != request.sample_id:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="Benchmark IDs do not match this experiment")
    feedback = request.model_dump()
    reward_result = calculate_reward(experiment["metrics"], feedback, experiment["decision"].get("reward_config"))
    failed = request.constraint_violation is True or (request.accuracy_score is not None and request.accuracy_score < .5) or (request.quality_rating is not None and request.quality_rating <= 2) or request.task_satisfied is False
    learning_weight = 1.0 if request.source == "benchmark" else .25
    stored = update_feedback(request.experiment_id, feedback, reward_result["reward"], request.source, learning_weight, failed)
    if not stored:
        from fastapi import HTTPException
        raise HTTPException(status_code=409, detail="Feedback was already recorded or the experiment disappeared")
    return {"experiment_id": request.experiment_id, "reward": reward_result,
            "learning_weight": learning_weight, "failure_observed": failed,
            "fallback": {"action": "baseline", "recommended": failed,
                         "reason": "Quality/correctness concern recorded; retry without lossy optimization." if failed else None},
            "learning_note": "User feedback updates the contextual policy at reduced weight and is never recorded as benchmark accuracy." if request.source == "user" else "Benchmark feedback updates the policy at full weight."}


@app.get("/api/adaptive/dashboard")
def adaptive_stats(limit: int = 100):
    return adaptive_dashboard(max(1, min(500, limit)))


@app.get("/api/adaptive/experiments/{experiment_id}")
def adaptive_experiment(experiment_id: str):
    result = get_experiment(experiment_id)
    if result is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Experiment not found")
    return result


@app.post("/api/adaptive/benchmark/compare")
def adaptive_benchmark_compare(request: BenchmarkCompareRequest):
    policies = ["fixed_rules", "layer2", "adaptive_bandit"]
    jobs = [(name, name) for name in policies] + [(f"arm:{action}", f"fixed_action:{action}") for action in ACTION_LABELS]
    results = {name: [] for name, _ in jobs}
    for index, sample in enumerate(request.samples):
        items = [ContextItem(**item.model_dump()) for item in sample.context]
        for policy_index, (condition, policy) in enumerate(jobs):
            output = adaptive_decide(sample.task, sample.prompt, items, policy=policy, epsilon=0,
                                     allow_exploration=False, persist_inputs=request.persist_inputs,
                                     random_seed=request.random_seed + index * len(policies) + policy_index,
                                     dataset_id=request.dataset_id, sample_id=sample.sample_id,
                                     model_profiles=[p.model_dump() for p in request.model_profiles],
                                     quality_requirement=request.quality_requirement)
            results[condition].append({"sample_id": sample.sample_id, "experiment_id": output["experiment_id"],
                                    "original_task": sample.task, "original_prompt": sample.prompt,
                                    "original_context": [x.__dict__ for x in items],
                                    "action": output["decision"]["selected_action"],
                                    "input_tokens": output["metrics"]["original_tokens"],
                                    "optimized_tokens": output["metrics"]["optimized_tokens"],
                                    "saved_tokens": output["metrics"]["saved_tokens"],
                                    "savings_percent": output["metrics"]["savings_percent"],
                                    "constraint_preservation": output["metrics"]["constraint_preservation"],
                                    "quality": None, "accuracy": None, "api_cost": None,
                                    "optimizer_latency_ms": output["metrics"]["optimizer_latency_ms"],
                                    "optimized_prompt": output["optimized_prompt"],
                                    "optimized_context": output["optimized_context"]})
    summary = {}
    for policy, rows in results.items():
        before = sum(r["input_tokens"] for r in rows)
        after = sum(r["optimized_tokens"] for r in rows)
        summary[policy] = {"samples": len(rows), "input_tokens": before, "optimized_tokens": after,
                           "saved_tokens": max(0, before-after),
                           "savings_percent": round(max(0, before-after) / before * 100, 2) if before else 0,
                           "constraint_pass_rate": round(sum(r["constraint_preservation"] == "pass" for r in rows) / len(rows) * 100, 2),
                           "quality": None, "accuracy": None, "api_cost": None}
    return {"dataset_id": request.dataset_id, "conditions": summary, "samples": results,
            "evaluation_scope": "Optimization-only paired comparison. No model outputs were generated; quality, accuracy, model latency and API cost remain unknown.",
            "benchmark_feedback_endpoint": "/api/adaptive/feedback"}
