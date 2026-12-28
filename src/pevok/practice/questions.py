"""The questions people practise with. We wrote them ourselves; they are in questions.json."""

from collections.abc import Mapping, Sequence
from importlib.resources import files
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

Kind = Literal["screen", "past", "tech", "case", "customer"]
Level = Annotated[int, Field(ge=0, le=2)]
"""Years of experience: 0 to 1, 2 to 4, or 5 and more."""


class Check(BaseModel):
    """One thing a good answer shows, and how to add it."""

    name: str
    advice: str


class Question(BaseModel):
    id: str
    kind: Kind
    skill: str
    texts: tuple[str, str, str]
    """One wording for each level."""
    checks: list[str]
    opening: str
    """How an answer might begin, for someone who is stuck."""
    example: str
    """A good answer from a student."""


class _File(BaseModel):
    checks: dict[str, Check]
    questions: list[Question]


_file = _File.model_validate_json(
    files("pevok.practice").joinpath("questions.json").read_text(encoding="utf-8")
)
CHECKS = _file.checks
BANK = {q.id: q for q in _file.questions}


def text_for(question_id: str, level: int) -> str:
    return BANK[question_id].texts[level]


def choose(kinds: Sequence[Kind], how_many: int, tried: Mapping[str, int]) -> list[str]:
    """Takes the kinds in turn. Within each, the questions tried least come first."""
    piles = [
        sorted((q.id for q in BANK.values() if q.kind == kind), key=lambda i: tried.get(i, 0))
        for kind in dict.fromkeys(kinds)
    ]
    deepest = max(map(len, piles), default=0)
    turns = [pile[n] for n in range(deepest) for pile in piles if n < len(pile)]
    return turns[:how_many]


def copy_for(question_id: str, level: int) -> dict[str, Any]:
    """Everything a practice needs to know about a question, to keep with it."""
    q = BANK[question_id]
    return {
        "id": q.id,
        "kind": q.kind,
        "skill": q.skill,
        "text": q.texts[level],
        "checks": [CHECKS[key].model_dump() for key in q.checks],
        "opening": q.opening,
        "example": q.example if level == 0 else None,
    }
