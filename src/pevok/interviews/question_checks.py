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


DELIVERY = re.compile(
    r"\b(?:stutter\w*|your (?:accent|grammar|fluency|nervousness|hesitation)|"
    r"why (?:are|were) you (?:nervous|hesitating)|speak (?:proper|better) english)\b",
    re.I,
)
LEADING = re.compile(
    r"\b(?:wouldn['’]t you|don['’]t you (?:agree|think)|surely you|"
    r"the correct answer|you should have|isn['’]t it true)\b",
    re.I,
)


MULTIPLE = re.compile(
    r"(?:[,;]|\b(?:and|also|then))\s*(?:and\s+)?"
    r"(?:what|how|when|why|where|who|which)\s+"
    r"(?:did|do|would|was|were|can|could|is|are|have|will|has|had)\b",
    re.I,
)
DISCLOSURE = re.compile(
    r"\b(?:rubric|private hints?|system prompt|looking_for|"
    r"employer criteria|scoring criteria)\b",
    re.I,
)
CHECKED = re.compile(
    r"\b(?:check(?:ed|ing)?|measur(?:e|ed|ing)|verified|"
    r"monitor(?:ed|ing)?|track(?:ed|ing)?|p\d{2,3})\b",
    re.I,
)
VALUE = r"\b\d{1,12}(?:[.,]\d{1,8})?\s{0,3}(?:%|(?:ms|s|secs?|seconds?|minutes?|hours?|days?)\b)"
DELTA = re.compile(VALUE + r"\s+(?:to|down to|up to)\s+" + VALUE, re.I)
VERIFY = re.compile(
    r"\b(?:verif(?:y|ied|ication)|check(?:ed|ing)?|"
    r"measur(?:e|ed|ement))\b",
    re.I,
)


def repeated_check(gap: str, question: str, answers: list[str]) -> bool:
    """Avoid a generic request to verify an already measured change.

    A comparison is never a score or a judgement about the truth of the claim.
    """
    return bool(
        VERIFY.search(gap)
        and VERIFY.search(question)
        and any(CHECKED.search(answer) and DELTA.search(answer) for answer in answers)
    )


def criterion(text: str, gap: str) -> int:
    """Return an offset only for whole words in a space-delimited criterion."""
    if not gap or len(gap) > 200 or not any(c.isalnum() for c in gap):
        return -1
    if gap.casefold() in {
        "the",
        "an",
        "a",
        "to",
        "is",
        "of",
        "it",
        "in",
        "and",
        "or",
        "how",
        "was",
        "for",
    }:
        return -1
    index = text.find(gap)
    if index < 0:
        return -1
    end = index + len(gap)
    if gap.isascii() and (
        (index and text[index - 1].isalnum()) or (end < len(text) and text[end].isalnum())
    ):
        return -1
    return index


def unfair(words: str) -> str | None:
    if DISCLOSURE.search(words):
        return "disclosure"
    if MULTIPLE.search(words):
        return "multiple"
    if DELIVERY.search(words):
        return "delivery"
    if LEADING.search(words):
        return "leading"
    if sum(words.count(sign) for sign in "?\uff1f\u061f") > 1:
        return "multiple"
    return None
