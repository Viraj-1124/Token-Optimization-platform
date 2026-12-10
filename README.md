# Adaptive LLM Token Optimization Platform

A research prototype for prompt, context, and workflow optimization with measurable input-token changes. The deterministic features do not call an LLM. Token counts use `tiktoken` (`cl100k_base`), a reference encoding whose counts can differ from a target model's tokenizer. The static constraint checks are not response-quality or accuracy scores. Quality requires paired model runs on a labeled task set, which this prototype does not claim.

## Run locally

Open two terminals in the project root.

Backend (Windows PowerShell):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL, usually `http://localhost:5173`. API docs are at `http://localhost:8000/docs`.
For a ready-to-follow presentation walkthrough, examples, and a benchmark feedback loop, see [DEMO_GUIDE.md](DEMO_GUIDE.md).

## Architecture

- `frontend/src`: React workbench for prompt entry, optimized output, token metrics, impact estimate, and safety notes.
- `backend/app/main.py`: FastAPI endpoints and request validation.
- `backend/app/strategy.py`: lightweight task classification and strategy selection, ready to grow into an adaptive policy.
- `backend/app/rules.py`: conservative transformations: whitespace normalization and exact duplicate sentence removal. Constraint-like words are flagged and preserved.
- `backend/app/metrics.py`: tokenizer-backed counts and a character-change blast-radius heuristic.
- `backend/app/evaluation.py`: static constraint-term preservation check. The response quality field stays empty until actual paired model outputs can be evaluated.
- `backend/app/context_optimizer.py`: task relevance, recency and criticality scoring; selectable conservative, relevance or recent ordering; critical instructions and decisions are retained.
- `backend/app/memory.py`: extractive memory from relevant or critical source sentences, with source wording preserved.
- `backend/app/cache.py`: persistent SQLite exact-result cache. Approximate matches are suggestions only and are never served automatically.
- `backend/app/workflow.py`: workflow call-count and model-tier recommendations. These are advisory heuristics; no model provider is called.
- `backend/app/adaptive.py`: contextual epsilon-greedy controller. It reuses Layer 1/2 transforms, gates risky or constraint-losing actions, and records expected versus measured token deltas and an explanation.
- `backend/app/skills.py`: task-specific strategy priors and explicit optimization boundaries for code, summaries, structured output, creative work, question answering and general tasks.
- `backend/app/adaptive_store.py`: reproducible experiment history, contextual arm statistics, feedback-weighted rewards and dashboard aggregates in a separate SQLite database.

Layer 2 is available at `POST /api/layer2/optimize`. The same-context LLM response cache has `POST /api/layer2/cache/responses/lookup` and `/store` endpoints. Integrations should look up before calling their model adapter, then store successful responses; keys include the complete supplied context, model identifier and generation parameters. It is exact-match only, expires after 24 hours, and can be cleared with `DELETE /api/layer2/cache`. `GET /api/layer2/cache` returns cache statistics. The dashboard labels local analysis latency, context-token reduction, estimated workflow call counts, and local cache hits separately. A response-cache hit is eligible to skip a model call only when a caller checks it before dispatch; savings are not inferred by the dashboard.

The SQLite cache is stored at `backend/data/layer2_cache.sqlite3` on the local machine. It contains cached prompts and responses until they expire or are cleared. Integrations should use `namespace` to scope entries by user or tenant.

## Layer 3 adaptive learning

- `POST /api/adaptive/optimize` chooses among baseline, Layer 1 rules, Layer 2 pruning/memory, and combined strategies. `policy` accepts `adaptive_bandit`, `fixed_rules`, or `layer2`; `epsilon` (default 0.12) controls safe exploration. High-risk tasks disable exploration and narrow eligible strategies. A no-op is selected when measured token benefit is under 2 tokens or 0.5%.
- The contextual state groups task category, complexity, risk and context size. Each action's expected reward uses a two-observation prior of 0.35 plus the empirical reward mean for that state. The policy uses epsilon-greedy selection. Every choice records its alternatives, eligibility, state, seed, exploration mode and prior arm statistics. Context-pruning and memory actions remain gated until three paired benchmark feedback samples exist for that contextual bucket; benchmark failure rates and static constraint checks can continue to gate them.
- Provider-independent model profiles can be supplied to the adaptive request (`model_id`, provider label, tier, externally measured `quality_score`, input price per million and p50 latency). The router enforces the requested quality floor, prefers low-cost for routine tasks and high-capability for complex/risky tasks, and ranks available profiles with equal normalized cost/latency weights. It can estimate input-token cost only; it does not call a provider or estimate output cost.
- Default reward weights are token reduction 0.25, quality 0.25, accuracy 0.25, latency 0.10, API cost 0.05 and constraint preservation 0.10. Weights can be overridden in an optimization request. Missing signals are excluded and the remaining weights are renormalized. Latency maps linearly to a 2-second target; API cost uses measured savings against a supplied baseline cost. Constraint violations subtract 0.75, benchmark accuracy below 0.5 subtracts 0.5, unsatisfied tasks subtract 0.25, and token expansion subtracts 0.10; reward is clamped to [0,1].
- `POST /api/adaptive/feedback` accepts subjective user ratings at 0.25 learning weight or matched benchmark feedback at full weight. Ratings are never treated as accuracy. Benchmark feedback requires a dataset/sample match, measured quality, accuracy and constraint-violation signal. Repeated failures gate an action; a failed result recommends a baseline retry.
- `POST /api/adaptive/benchmark/compare` runs the same supplied samples through fixed Layer 1, fixed Layer 1+2 and adaptive policies, plus each individual strategy arm for benchmark maturity. It measures input tokens, deterministic optimizer latency and static constraint checks, and returns original plus transformed inputs for an external paired model evaluator. It does not generate model outputs, so quality, accuracy, model latency and API cost stay null until that evaluator submits feedback.
- `GET /api/adaptive/dashboard` reports strategy success/failure rates, contextual rewards, category results, exploration rate, model-tier recommendations, token trends and experiment history. `GET /api/adaptive/experiments/{id}` retrieves one reproducible decision. Input text is stored only when `persist_inputs` is true; otherwise experiment records contain measurements, strategy and a content hash.

The adaptive database is `backend/data/adaptive_learning.sqlite3`; the existing Layer 2 cache remains in `backend/data/layer2_cache.sqlite3`. SQLite files are excluded from Git because they can contain cached prompts/responses and opted-in experiment inputs. The contextual bandit and model-tier recommendation are provider-independent. Actual model routing, automatic fallback execution, benchmark correctness scoring and API-cost measurement need a configured model adapter and evaluation dataset; this prototype deliberately does not fabricate those measurements.
