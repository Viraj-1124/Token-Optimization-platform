"""Task-aware context ranking and conservative pruning."""
import re
from collections import Counter
from dataclasses import dataclass
from .metrics import token_count

CRITICAL_RE = re.compile(r"\b(must|never|always|do not|don't|only|exactly|constraint|decision|requirement|deadline|prefer|avoid|important)\b", re.I)
WORD_RE = re.compile(r"[a-z0-9_]{2,}", re.I)


@dataclass
class ContextItem:
    role: str
    content: str
    kind: str = "conversation"
    timestamp: str | None = None


def _terms(text: str) -> set[str]:
    return {w.lower() for w in WORD_RE.findall(text)}


def rank_item(item: ContextItem, task_terms: set[str], index: int, total: int) -> tuple[float, str]:
    terms = _terms(item.content)
    relevance = len(terms & task_terms) / max(1, len(task_terms))
    recency = (index + 1) / max(1, total)
    critical = bool(CRITICAL_RE.search(item.content)) or item.kind in {"instruction", "decision", "memory"}
    score = relevance * .65 + recency * .15 + (0.7 if critical else 0) + (0.1 if item.kind == "retrieved" else 0)
    return score, "critical" if critical else "task-relevant" if relevance else "low-relevance"


def optimize_context(task: str, items: list[ContextItem], strategy: str = "relevance", max_items: int = 16) -> dict:
    task_terms = _terms(task)
    ranked = []
    for idx, item in enumerate(items):
        score, reason = rank_item(item, task_terms, idx, len(items))
        ranked.append((idx, item, score, reason))
    if strategy not in {"relevance", "recent", "conservative"}:
        strategy = "conservative"
    def ordering(row):
        idx, item, score, _ = row
        if strategy == "recent": return (item.kind in {"instruction", "decision"}, idx)
        if strategy == "relevance": return (item.kind in {"instruction", "decision"}, score, idx)
        return (item.kind in {"instruction", "decision"} or bool(CRITICAL_RE.search(item.content)), score, idx)
    chosen = sorted(ranked, key=ordering, reverse=True)[:max_items]
    chosen_ids = {id(row[1]) for row in chosen}
    selected, seen, reasons, selected_indices = [], set(), [], set()
    # Restore conversation order; preserve all critical material even over soft limits.
    for idx, item, score, reason in ranked:
        key = re.sub(r"\s+", " ", item.content).strip().casefold()
        must_keep = item.kind in {"instruction", "decision"} or bool(CRITICAL_RE.search(item.content))
        if must_keep or (id(item) in chosen_ids and key not in seen):
            if key not in seen:
                selected.append(item)
                selected_indices.add(idx)
                seen.add(key)
                reasons.append({"index": idx, "reason": reason, "score": round(score, 3)})
    removed = [i for i in range(len(items)) if i not in selected_indices]
    raw = "\n".join(f"[{x.role}/{x.kind}] {x.content}" for x in items)
    optimized = "\n".join(f"[{x.role}/{x.kind}] {x.content}" for x in selected)
    original_tokens, tokenizer = token_count(raw)
    optimized_tokens, _ = token_count(optimized)
    return {"items": [x.__dict__ for x in selected], "reasons": reasons, "removed_indices": removed,
            "original_tokens": original_tokens, "optimized_tokens": optimized_tokens,
            "tokens_saved": max(0, original_tokens - optimized_tokens),
            "savings_percent": round(max(0, original_tokens - optimized_tokens) / original_tokens * 100, 2) if original_tokens else 0,
            "tokenizer": tokenizer, "strategy": strategy,
            "note": "Critical instructions and decisions are retained. Relevance ranking is lexical; review before deployment."}
