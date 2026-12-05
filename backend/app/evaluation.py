"""Static constraint preservation check; paired model evaluation is a future adapter."""
from .rules import CRITICAL


def evaluate(prompt: str, optimized: str) -> dict:
    original_constraints = {m.group(0).casefold() for m in CRITICAL.finditer(prompt)}
    optimized_constraints = {m.group(0).casefold() for m in CRITICAL.finditer(optimized)}
    preserved = original_constraints <= optimized_constraints
    return {"constraint_preservation": "pass" if preserved else "review",
            "preserved_constraint_terms": len(original_constraints & optimized_constraints),
            "original_constraint_terms": len(original_constraints), "quality_score": None,
            "quality_note": "Quality and accuracy require paired model runs against a labeled task set; no quality score is fabricated."}
