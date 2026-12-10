# TokenLab Project Division

## Team and allocation

The project is divided into four full-stack work packages. Each person owns backend logic, its API/UI connection, and the matching frontend experience. The target is approximately **25% of the implementation effort per person**; all four packages are rated **4/5** for complexity because each includes feature logic, integration, and measurable outputs.

| Person | Full-stack responsibility | Estimated effort | Complexity |
|---|---|---:|---:|
| Ira Khandelwal (Roll 70) | Prompt optimization, shared token/constraint metrics, and Layer 1 UI | 25% | 4/5 |
| Aashay Dhoke (Roll 74) | Context pruning, conversation memory, exact-match cache, and Layer 2 UI | 25% | 4/5 |
| Rushikesh Shinde (Roll 67) | Adaptive strategy selection, risk gates, task skills, and Layer 3 decision UI | 25% | 4/5 |
| Guruprasad Melinkeri (Roll 72) | Workflow/model recommendations, benchmark comparison, experiment history, and research dashboard | 25% | 4/5 |

The effort estimate includes the frontend, backend, API integration, explanation of measured results, and hand-off work. It does not mean each person edits an equal number of lines; the modules differ in size but are balanced by algorithm and integration complexity.

## Person 1 — Ira Khandelwal: Prompt Optimization and Shared Metrics

**Backend code to own**

- `backend/app/rules.py` — whitespace normalization, duplicate-sentence cleanup, and conservative prompt transformations.
- `backend/app/strategy.py` — task classification and Layer 1 strategy selection.
- `backend/app/metrics.py` — tokenizer-based counts, input reduction, and blast-radius metrics.
- `backend/app/evaluation.py` — static constraint-term preservation checks and their limitations.
- `backend/app/main.py` — `OptimizeRequest` and `POST /api/optimize` (`optimize_prompt`). Keep edits within this request/endpoint block.

**Frontend code to own**

- `frontend/src/main.jsx` — Layer 1 prompt input/result branch (`layer === 'prompt'`), the `run()` handler, and prompt/result state.
- Create `frontend/src/components/PromptOptimizer.jsx` for the Layer 1 form, result, and safety explanation when extracting UI from `App()`.
- Create `frontend/src/components/SharedTokenMetrics.jsx` for reusable original/optimized token counts, saved tokens, savings percentage, and clearly labeled constraint status. Agree its props with the other three owners before using it in their panels.
- `frontend/src/style.css` — Layer 1-specific visual rules; keep global styles separate from feature styles.

**Deliverable**

An end-to-end prompt optimization path that accepts a prompt, returns the transformed prompt and measurable input-token changes, and explains that a static lexical check is not a semantic quality score. The shared metric component should be usable by the Layer 2 and Layer 3 panels without changing the meaning of their API fields.

## Person 2 — Aashay Dhoke: Context, Memory, and Caching

**Backend code to own**

- `backend/app/context_optimizer.py` — relevance, recency, and criticality ranking, pruning strategies, and retention of critical context.
- `backend/app/memory.py` — compact, source-preserving extractive conversation memory.
- `backend/app/cache.py` — local analysis cache and exact-match response-cache keys, expiry, lookup, storage, statistics, and clear behavior.
- `backend/app/main.py` — `ContextItemRequest`, `Layer2Request`, cache request models, and `POST /api/layer2/optimize` plus `/api/layer2/cache/*` endpoints. Keep edits within the Layer 2 request/endpoint blocks.

**Frontend code to own**

- `frontend/src/main.jsx` — Layer 2 context/task state, `runLayer2()`, and the `layer === 'context'` branch.
- Create `frontend/src/components/ContextWorkflowPanel.jsx` for context entry, pruning/memory/cache controls, retained-context output, and context-specific metrics.
- `frontend/src/layer2.css` — Layer 2 layout and result styling.

**Deliverable**

An end-to-end context optimization path that lets users choose pruning behavior, inspect retained context and memory, and see cache results separately from token savings. Cache hits must not be described as input-token savings or avoided provider calls unless an integration actually checks the response cache before dispatching a model request.

## Person 3 — Rushikesh Shinde: Adaptive Strategy and Risk Controls

**Backend code to own**

- `backend/app/adaptive.py` — contextual state, candidate strategy generation, eligibility gates, epsilon-greedy selection, decision explanation, and reward calculation.
- `backend/app/skills.py` — task-specific strategy priors and optimization boundaries.
- `backend/app/main.py` — `AdaptiveRequest`, `AdaptiveFeedbackRequest`, `POST /api/adaptive/optimize`, and `POST /api/adaptive/feedback`. Keep edits within the Layer 3 decision/feedback request and endpoint blocks.
- Use the persistence functions owned by Person 4 through the existing `adaptive_store.py` interface; coordinate before changing function names or record fields.

**Frontend code to own**

- `frontend/src/main.jsx` — adaptive task/prompt inputs, policy selection, `runAdaptive()`, selected-action explanation, alternatives, and subjective user feedback (`sendAdaptiveFeedback`).
- Create `frontend/src/components/AdaptiveStrategyPanel.jsx` for the strategy form and decision explanation when extracting UI from `App()`.
- Create `frontend/src/adaptive-strategy.css` for strategy-selection and decision-result styling. Keep benchmark and dashboard styling with Person 4.

**Deliverable**

An adaptive decision path that shows the chosen action, why it was eligible, alternatives considered, and whether the policy explored or exploited. Risk and constraint gates must remain authoritative. A user rating is a subjective learning signal and must not be labeled as benchmark accuracy.

## Person 4 — Guruprasad Melinkeri: Routing, Benchmarking, and Learning Dashboard

**Backend code to own**

- `backend/app/workflow.py` — workflow and provider-independent model-tier recommendations using supplied profiles and quality/cost/latency fields.
- `backend/app/adaptive_store.py` — SQLite experiment persistence, feedback updates/statistics, experiment lookup, and dashboard aggregates. Keep its public interface stable for Person 3.
- `backend/app/main.py` — `ModelProfileRequest`, benchmark request models, `POST /api/adaptive/benchmark/compare`, `GET /api/adaptive/dashboard`, and `GET /api/adaptive/experiments/{experiment_id}`. Keep edits within these model/endpoint blocks.
- Coordinate with Person 2: `workflow.py` is also called by the Layer 2 endpoint, but Person 2 owns that endpoint and Person 4 owns workflow recommendation behavior.

**Frontend code to own**

- `frontend/src/main.jsx` — optional model-profile input, `comparePolicies()`, `submitBenchmarkFeedback()`, `loadAdaptiveDashboard()`, benchmark comparison and paired-evaluation panels, and learning-dashboard/history view.
- Create `frontend/src/components/ResearchDashboard.jsx` for policy comparisons, benchmark feedback, experiment history, and dashboard aggregates when extracting UI from `App()`.
- Create `frontend/src/adaptive-evaluation.css` for routing, benchmark, and dashboard styling.

**Deliverable**

A research view that compares the same samples across fixed and adaptive policies, records externally measured paired feedback, and displays stored experiment/reward trends. Model routing stays advisory: do not report a real provider call, automatic fallback, model quality, or API cost unless an adapter/evaluator has supplied those measurements.

## Shared integration boundaries

The current frontend keeps most state, handlers, and page branches in `frontend/src/main.jsx` inside one `App()` function. To avoid four people editing the same JSX at once, each owner should first move their assigned panel into the component file listed above. Keep `main.jsx` as the shared shell that passes inputs and results through agreed props. Make small, scoped edits to `backend/app/main.py`; do not reformat or rewrite the whole file while another person is working on a different endpoint block.

Agree on these response fields before parallel work proceeds:

- **Prompt metrics (Person 1):** `original_tokens`, `optimized_tokens`, `saved_tokens`, `savings_percent`, tokenizer name, and constraint-preservation result.
- **Context result (Person 2):** original and optimized context, retained memory, pruning strategy, cache status, and context-token metrics. Keep local-cache and response-cache outcomes distinct.
- **Adaptive decision (Person 3):** selected action, selection mode, explanation, eligible alternatives, risk/constraint status, expected savings, and experiment ID.
- **Research/evaluation (Person 4):** benchmark dataset/sample IDs, per-policy measured input metrics, feedback provenance, reward/dashboard summaries, and advisory model/workflow results.

All owners should use the current implementation and `README.md` as the source of truth. The project currently performs deterministic optimization and recommendations; it does **not** call an LLM. Do not claim response quality, accuracy, provider latency, or actual API-cost savings from token counts alone.

## Suggested collaboration order

1. Agree on the response-field contracts above and create separate branches for the four work packages.
2. Extract the four frontend panels into separate component files so feature work can proceed without repeated conflicts in `main.jsx`.
3. Implement and review each owner's backend endpoint/module together with their frontend panel.
4. Integrate the panels through the shared shell, then review each layer's metrics and research claims as a group.
