from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .strategy import classify, select_strategy
from .rules import apply_rules
from .metrics import compare, blast_radius
from .evaluation import evaluate

app = FastAPI(title="Adaptive LLM Token Optimization Platform", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])


class OptimizeRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=50000)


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
