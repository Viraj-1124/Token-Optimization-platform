# Adaptive LLM Token Optimization Platform

A research prototype for conservative prompt cleanup with measurable input-token changes. The first version uses local deterministic rules and does not call an LLM. It reports token counts with `tiktoken` (`cl100k_base`); that encoding is a useful reference tokenizer, but counts can differ from a target model's tokenizer. The static constraint check is not a response-quality or accuracy score. Quality requires paired model runs on a labeled task set, which is deliberately left unclaimed in this prototype.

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

## Architecture

- `frontend/src`: React workbench for prompt entry, optimized output, token metrics, impact estimate, and safety notes.
- `backend/app/main.py`: FastAPI endpoints and request validation.
- `backend/app/strategy.py`: lightweight task classification and strategy selection, ready to grow into an adaptive policy.
- `backend/app/rules.py`: conservative transformations: whitespace normalization and exact duplicate sentence removal. Constraint-like words are flagged and preserved.
- `backend/app/metrics.py`: tokenizer-backed counts and a character-change blast-radius heuristic.
- `backend/app/evaluation.py`: static constraint-term preservation check. The response quality field stays empty until actual paired model outputs can be evaluated.

The next research step is a versioned benchmark dataset plus a model adapter that runs original and optimized prompts against the same model, scores task-specific correctness/quality, records latency and cost, and rejects strategies that exceed a quality-loss threshold. Those observations can later train a contextual bandit or reinforcement-learning policy without changing the API boundary.
