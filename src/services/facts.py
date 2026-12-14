"""Extract explicit user-declared facts and detect memory-recall questions."""

import re

# Each tuple maps a fact name to a regex pattern with one capture group
FACT_PATTERNS = [
    ("name", r"\bmy name is\s+([a-z][a-z -]{0,35}?)(?=\s+and\b|[.,!?]|$)"),
    ("favorite_programming_language", r"\bmy favou?rite programming language is\s+([a-z+#.0-9-]+)"),
    ("favorite_programming_language", r"\b(?:i prefer|i now prefer|i prefer using)\s+(python|java|javascript|typescript|go|rust|c\+\+|c#)\b"),
    ("order_id", r"\bORD[- ]?(\d{4})\b"),
    ("notification_preference", r"\bi prefer\s+(email|sms|text|phone)\s+notifications?"),
]

# Phrases that indicate the user is asking about previously shared info
MEMORY_PHRASES = (
    "what is my name",
    "what's my name",
    "what was my name",
    "what is my favorite",
    "what is my favourite",
    "what programming language",
    "what language do i prefer",
    "what did i tell you",
    "what was my order number",
    "what is my order number",
    "remember about me",
    "remember my",
    "summarize our conversation",
    "summarise our conversation",
    "what did we discuss",
    "what do you know about me",
)


def extract_facts(text: str) -> dict[str, str]:
    """Return explicit facts found in the user's message."""
    found: dict[str, str] = {}

    for key, pattern in FACT_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue

        value = match.group(1).strip().rstrip(".,!?")
        if key == "order_id":
            value = f"ORD-{value}"

        found[key] = value

    return found


def memory_question(question: str) -> bool:
    """Return True if the question asks about past conversation or saved facts."""
    lowered = question.lower()
    for phrase in MEMORY_PHRASES:
        if phrase in lowered:
            return True
    return False
