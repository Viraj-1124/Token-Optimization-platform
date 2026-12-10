"""Task classification and adaptive strategy selection."""
import re

TASKS = {
    "code": re.compile(r"\b(code|function|class|debug|bug|api|python|javascript|typescript|sql|implement)\b", re.I),
    "summary": re.compile(r"\b(summar|summary|summarize|tl;dr|key points)\b", re.I),
    "structured": re.compile(r"\b(json|yaml|xml|schema|csv|structured|format)\b", re.I),
    "creative": re.compile(r"\b(story|poem|creative|fiction|dialogue|brainstorm)\b", re.I),
    "question_answering": re.compile(r"\b(question|answer|explain|what|why|how|who|when|where)\b", re.I),
}
STRATEGIES = {
    "code": "Code task: conservative normalization; preserve specifications and examples",
    "summary": "Summary task: conservative normalization; preserve source scope and length constraints",
    "structured": "Structured-output task: preserve format and schema requirements",
    "creative": "Creative task: preserve style, tone, and content requirements",
    "question_answering": "Question-answering task: retrieve only task-relevant context and preserve requested scope",
    "general": "General task: conservative normalization and exact-duplicate removal",
}


def classify(prompt: str) -> str:
    scores = {name: len(rx.findall(prompt)) for name, rx in TASKS.items()}
    category = max(scores, key=scores.get)
    return category if scores[category] else "general"


def select_strategy(category: str) -> str:
    return STRATEGIES[category]
