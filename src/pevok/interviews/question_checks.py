"""Shared, limited text checks for proposed questions."""

import re

from pevok.core.text import visible

# A narrow backstop for common English prompts. A person still reviews every plan.
PRIVATE = re.compile(
    r"\b(marital status|married|pregnan\w*|religion|religious beliefs|ethnicity|nationality|"
    r"sexual orientation|political beliefs|date of birth|your age|how old are you|"
    r"your (?:children|family|health|disability|medical history)|do you have (?:kids|children)|"
    r"where were you born|your race|your gender)\b",
    re.I,
)
SENSITIVE_REQUEST = re.compile(
    r"\b(?:ask(?:s|ing|ed)? for|request(?:s|ing|ed)?|collect(?:s|ing|ed)?|send|upload|provide)"
    r"\b[^.!?]{0,90}\b(?:government(?:-issued)? id|passport|bank statement|"
    r"(?:credit|debit) card number|password|social security number)s?\b",
    re.I,
)


def private(text: str) -> bool:
    clean = " ".join(visible(text).split())
    return bool(PRIVATE.search(clean) or SENSITIVE_REQUEST.search(clean))


def normalized(text: str) -> str:
    return " ".join(visible(text).casefold().split()).rstrip("?.!").strip()
