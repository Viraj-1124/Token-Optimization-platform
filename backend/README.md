# Backend

Deterministic FastAPI service. Token counts use `tiktoken`'s `cl100k_base` if installed; otherwise the API clearly labels a regex estimate. Quality is deliberately not scored without paired model outputs or a labeled evaluation set.

Run from this folder: `python -m venv .venv`, activate it, `pip install -r requirements.txt`, then `uvicorn app.main:app --reload --port 8000`.
