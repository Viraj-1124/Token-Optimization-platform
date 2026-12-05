"""Safe, local transformations: whitespace normalization and exact duplicates only."""
import re

CRITICAL = re.compile(
    r"\b(must|never|always|do not|don't|only|exactly|at least|at most|under|maximum|minimum|"
    r"return|output|format|json|schema|cite|citation|source|deadline|before|after|except|unless|"
    r"not|no more than|less than|greater than)\b", re.I
)


def apply_rules(prompt: str) -> tuple[str, list[str], list[str]]:
    changes: list[str] = []
    warnings: list[str] = []
    text = prompt.replace("\r\n", "\n").replace("\r", "\n")
    compact = re.sub(r"[ \t]+", " ", text)
    compact = re.sub(r" *\n[ \t]*", "\n", compact)
    compact = re.sub(r"\n{3,}", "\n\n", compact).strip()
    if compact != text.strip():
        changes.append("Normalized repeated whitespace and blank lines")
    seen: set[str] = set()
    removed = 0
    unique_lines: list[str] = []
    for line in compact.split("\n"):
        unique: list[str] = []
        for part in re.split(r"(?<=[.!?])\s+", line):
            key = re.sub(r"\s+", " ", part).strip().casefold()
            if key and key in seen:
                removed += 1
                continue
            if key:
                seen.add(key)
            unique.append(part)
        unique_lines.append(" ".join(unique))
    compact = "\n".join(unique_lines)
    if removed:
        changes.append(f"Removed {removed} exact duplicate sentence(s)")
    if CRITICAL.search(compact):
        warnings.append("Constraint-like language detected; preserved verbatim. Review before using a shortened variant.")
    if not changes:
        changes.append("No safe token-reducing rewrite found; kept the prompt unchanged")
    return compact, changes, warnings
