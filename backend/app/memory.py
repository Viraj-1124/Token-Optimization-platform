"""Extractive compact conversation memory; no model-generated claims."""
import re
from .context_optimizer import ContextItem, CRITICAL_RE, _terms
from .metrics import token_count


def compact_memory(task: str, items: list[ContextItem], max_sentences: int = 8) -> dict:
    terms = _terms(task)
    ranked = []
    for i, item in enumerate(items):
        for sentence_index, sentence in enumerate(re.split(r"(?<=[.!?])\s+|\n+", item.content)):
            sentence = sentence.strip()
            if not sentence: continue
            overlap = len(_terms(sentence) & terms) / max(1, len(terms))
            critical = bool(CRITICAL_RE.search(sentence)) or item.kind in {"instruction", "decision"}
            ranked.append((critical, overlap, i, sentence_index, item.role, item.kind, sentence))
    critical = [row for row in ranked if row[0]]
    remaining = sorted((row for row in ranked if not row[0]), key=lambda row: (row[1], row[2]), reverse=True)
    selected = critical + remaining[:max(0, max_sentences - len(critical))]
    selected.sort(key=lambda row: (row[2], row[3]))
    lines = [f"[{role}/{kind}] {sentence}" for _, _, _, _, role, kind, sentence in selected]
    memory = "\n".join(dict.fromkeys(lines))
    original = "\n".join(f"[{x.role}/{x.kind}] {x.content}" for x in items)
    before, tokenizer = token_count(original)
    after, _ = token_count(memory)
    saved = max(0, before-after)
    return {"memory": memory, "sentences_kept": len(set(lines)),
            "sentences_seen": len(ranked), "method": "extractive relevance + critical-term retention",
            "original_tokens": before, "memory_tokens": after, "tokens_saved": saved,
            "savings_percent": round(saved / before * 100, 2) if before else 0, "tokenizer": tokenizer,
            "note": "Extractive memory preserves source wording; it does not infer or summarize unstated facts."}
