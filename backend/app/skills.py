"""Task-specific reusable policy priors and non-negotiable boundaries."""
SKILLS = {
    "code": {"preferred_actions": ["prompt_rules", "context_conservative", "prompt_context"],
             "aggression": "conservative", "boundary": "Retain specifications, examples, API contracts and error details."},
    "summary": {"preferred_actions": ["context_relevance", "context_memory", "combined_memory"],
                "aggression": "moderate", "boundary": "Retain source scope, decisions, caveats and requested length."},
    "structured": {"preferred_actions": ["prompt_rules", "context_conservative", "prompt_context"],
                   "aggression": "conservative", "boundary": "Retain exact output format, schema, keys and validation rules."},
    "creative": {"preferred_actions": ["context_recent", "context_conservative", "prompt_rules"],
                 "aggression": "conservative", "boundary": "Retain style, tone, character and content requirements."},
    "question_answering": {"preferred_actions": ["context_relevance", "prompt_context", "context_conservative"],
                           "aggression": "moderate", "boundary": "Retain evidence, qualifiers and the full question scope."},
    "general": {"preferred_actions": ["prompt_rules", "context_conservative"],
                "aggression": "conservative", "boundary": "Keep constraints and decisions; prefer a no-op when savings are negligible."},
}


def skill_for(category: str) -> dict:
    return {"category": category, **SKILLS.get(category, SKILLS["general"])}
