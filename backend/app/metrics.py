"""Token counts and transparent impact estimates."""
import re


def token_count(text: str) -> tuple[int, str]:
    try:
        import tiktoken  # type: ignore
        return len(tiktoken.get_encoding("cl100k_base").encode(text)), "tiktoken cl100k_base"
    except ImportError:
        return len(re.findall(r"\w+|[^\w\s]", text)), "regex word/punctuation estimate"


def compare(original: str, optimized: str) -> dict:
    before, method = token_count(original)
    after, _ = token_count(optimized)
    saved = max(0, before - after)
    return {"original_tokens": before, "optimized_tokens": after, "saved_tokens": saved,
            "savings_percent": round(saved / before * 100, 2) if before else 0, "tokenizer": method}


def blast_radius(original: str, optimized: str) -> dict:
    ratio = 1 - (len(optimized) / len(original)) if original else 0
    return {"level": "low" if ratio < .05 else "medium" if ratio < .2 else "high",
            "character_change_percent": round(max(0, ratio) * 100, 2),
            "note": "Heuristic estimate only. Validate output quality on representative tasks before deployment."}
