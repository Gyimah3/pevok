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
# "If a page got slow, what would you check?" names a situation first. It is one question.
SITUATION = re.compile(
    r"^\s*(?:(?:if|imagine|suppose)\b"
    r"|when\b(?!\s+(?:did|do|would|was|were|can|could|is|are|have|will|has|had)\b))[^,?.]*,",
    re.I,
)
CLOSED = re.compile(r"^\s*(?:did|do|does|have|has|had|is|are|was|were|can|could|will)\b", re.I)
_SMALL = frozenset(
    "a an and did do how in it of on that the their they to was were what you".split()
)
DISCLOSURE = re.compile(
    r"\b(?:rubric|private hints?|system prompt|looking_for|"
    r"employer criteria|scoring criteria)\b",
    re.I,
)


def weak(words: str, need: str) -> bool:
    """A yes or no is enough to answer it (English only), or it just asks for the point again."""
    said, wanted = (
        # The first letters are enough: "ask" and "asked" are the same word here.
        {word[:3] for word in set(re.findall(r"\w+", normalized(text))) - _SMALL}
        for text in (words, need)
    )
    return bool(CLOSED.search(words)) or said <= wanted


def unfair(words: str) -> str | None:
    if DISCLOSURE.search(words):
        return "disclosure"
    if MULTIPLE.search(SITUATION.sub("", words, count=1)):
        return "multiple"
    if DELIVERY.search(words):
        return "delivery"
    if LEADING.search(words):
        return "leading"
    if sum(words.count(sign) for sign in "?\uff1f\u061f") > 1:
        return "multiple"
    return None
