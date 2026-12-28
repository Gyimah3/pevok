"""Employer-only preparation. No interview or candidate records are inputs."""

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pevok.core.text import Storable, visible
from pevok.interviews.question_checks import normalized, private
from pevok.interviews.run import Refused

Short = Annotated[Storable, Field(max_length=200)]
MOST_AREAS = 6
Detail = Annotated[Storable, Field(max_length=1000)]


class Area(BaseModel):
    model_config = ConfigDict(extra="forbid")
    area: Short
    why: Detail
    question: Detail
    evidence: Detail
    """What a good answer shows, one point on each line. Follow-ups come from these."""

    @model_validator(mode="before")
    @classmethod
    def _drop_the_old_probe(cls, given: Any) -> Any:
        """Drafts saved before the list have a note on when to follow up."""
        if isinstance(given, dict) and "probe" in given:
            return {k: v for k, v in given.items() if k != "probe"}
        return given


class Preparation(BaseModel):
    """Autosaved separately from the questions that an invitation can use."""

    model_config = ConfigDict(extra="forbid")
    mode: Literal["run", "help"]
    field: Short = ""
    description: Annotated[Storable, Field(max_length=6000)] = ""
    priorities: Detail = ""
    seniority: Literal["junior", "intermediate", "senior"] = "intermediate"
    tone: Literal["friendly", "direct", "formal"] = "friendly"
    areas: list[Area] = Field(default_factory=list, max_length=MOST_AREAS)


def require_brief(title: str, brief: Preparation | None) -> Preparation:
    if not title.strip():
        raise Refused("missing_title")
    if not brief or not brief.field.strip():
        raise Refused("missing_field")
    if len(brief.description.strip()) < 30:
        raise Refused("missing_work")
    if not brief.priorities.strip():
        raise Refused("missing_priorities")
    return brief


PAST_JOB = re.compile(
    r"\b(previous|prior|last|current|former) (?:employer|job|workplace|company|role|manager)\b"
    r"|\bat (?:your )?work\b|\bprofessional experience\b",
    re.I,
)


def opening(area: Area) -> str:
    return normalized(area.question)


def check_new(brief: Preparation, proposed: list[Area]) -> None:
    prior = {opening(area) for area in brief.areas}
    if any(opening(area) in prior for area in proposed):
        raise Refused("same_question")


def review(brief: Preparation, level: int) -> None:
    if not brief.areas:
        raise Refused("incomplete_area")
    seen = set()
    for area in brief.areas:
        words = [visible(value).strip() for value in area.model_dump().values()]
        if not all(words):
            raise Refused("incomplete_area")
        if any(private(value) for value in words):
            raise Refused("private_question")
        if level == 0 and PAST_JOB.search(f"{area.question} {area.evidence}"):
            raise Refused("beginner_question")
        normalized = opening(area)
        if normalized in seen:
            raise Refused("duplicate_question")
        seen.add(normalized)


def opening_seconds(minutes: int, count: int, follow_ups: int) -> int:
    """Reserve a minute per permitted follow-up. Use half minutes for short interviews."""
    available = minutes * 60 // count - 60 * follow_ups
    if available < 30:
        raise Refused("plan_too_long")
    return min(3600, available // 30 * 30)
