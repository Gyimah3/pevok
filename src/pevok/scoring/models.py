"""The words the scoring uses. No numbers, no ranking."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Level(StrEnum):
    SHOWN = "shown"
    PARTLY = "partly"
    NOT_SHOWN = "not_shown"
    NO_PROOF = "no_proof"
    NOT_ASKED = "not_asked"
    SKIPPED = "skipped"


JudgedLevel = Literal[Level.SHOWN, Level.PARTLY, Level.NOT_SHOWN]
"""The only levels a person or an AI may give. Our own code decides the others."""


class Question(BaseModel):
    id: str
    text: str
    looking_for: str


class Answer(BaseModel):
    question_id: str
    turns: list[str]
    """What the candidate said, one entry per turn."""
    status: Literal["answered", "not_asked", "skipped"] = "answered"


class Judgement(BaseModel):
    """One opinion from the AI about one answer."""

    level: JudgedLevel = Field(description="How well the answer shows what we look for.")
    quote: str = Field(description="Exact words copied from one turn, or empty if not_shown.")
    reason: str = Field(description="Why the quote supports the level, in one sentence.")
    missing: str = Field(description="What a fuller answer would have included, or empty.")


class Score(BaseModel):
    question_id: str
    level: Level
    quote: str = ""
    reason: str = ""
    missing: str = ""
    votes: list[Level] = Field(default_factory=list)
    failed_votes: int = 0
    needs_review: bool = False
