"""Decides what happens next in an interview: the order, the clock and the skipping.

Plain rules with no database and no AI, so every decision can be tested and explained.
The AI may only suggest the words of a follow-up question.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

GRACE_SECONDS = 5
"""Extra time for an answer that was sent at the last moment on a slow connection."""


class PlanQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=2_000)
    looking_for: str = Field(min_length=1, max_length=2_000)
    seconds: int = Field(ge=30, le=3600)
    required: bool = True
    max_follow_ups: int = Field(default=1, ge=0, le=3)
    follow_up_about: str = Field(default="", max_length=2_000)
    """What the employer wants a follow-up to ask about, if anything special."""


class Plan(BaseModel):
    """The questions, copied into each interview so later edits cannot change it."""

    model_config = ConfigDict(extra="forbid")

    seconds: int = Field(ge=30, le=4 * 3600)
    follow_up_seconds: int = Field(default=60, ge=15, le=600)
    questions: list[PlanQuestion] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _can_work(self) -> Self:
        if len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("Every question needs its own id")
        if self.required_after(-1) > self.seconds:
            raise ValueError("The required questions need more time than the interview has")
        return self

    def required_after(self, index: int) -> int:
        return sum(q.seconds for q in self.questions[index + 1 :] if q.required)


class Progress(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: Literal["ready", "asking", "thinking", "finished"] = "ready"
    turn: int = 0
    """Goes up with every question and follow-up shown."""
    question: int = -1
    follow_ups: int = 0
    used: float = 0
    """Seconds the candidate has used. Waiting for the AI does not count."""
    allowed: float = 0
    asked_at: datetime | None = None


@dataclass(frozen=True)
class Ask:
    turn: int
    question_id: str
    text: str
    follow_up: bool
    seconds: float


@dataclass(frozen=True)
class Skip:
    question_id: str
    why: Literal["skipped", "not_asked"]


@dataclass(frozen=True)
class TimeUp:
    question_id: str


@dataclass(frozen=True)
class Finish:
    pass


Action = Ask | Skip | TimeUp | Finish
Step = tuple[Progress, list[Action]]


def start(plan: Plan, p: Progress, now: datetime) -> Step:
    return _next_question(plan, p, now) if p.status == "ready" else (p, [])


def answered(p: Progress, now: datetime) -> Progress:
    """Stops the clock."""
    if p.asked_at is None:
        raise ValueError("No question is open")
    took = min(max((now - p.asked_at).total_seconds(), 0), p.allowed)
    return p.model_copy(update={"status": "thinking", "used": p.used + took, "asked_at": None})


def may_follow_up(plan: Plan, p: Progress) -> bool:
    return p.follow_ups < plan.questions[
        p.question
    ].max_follow_ups and plan.seconds - p.used >= plan.follow_up_seconds + plan.required_after(
        p.question
    )


def move_on(plan: Plan, p: Progress, now: datetime, follow_up: str | None) -> Step:
    if follow_up is None or not may_follow_up(plan, p):
        return _next_question(plan, p, now)
    p = p.model_copy(update={"follow_ups": p.follow_ups + 1})
    return _ask(p, now, plan.questions[p.question].id, follow_up, True, plan.follow_up_seconds)


def time_up(plan: Plan, p: Progress, turn: int, now: datetime) -> Step:
    if p.status != "asking" or p.turn != turn or p.asked_at is None:
        return p, []
    if (now - p.asked_at).total_seconds() < p.allowed + GRACE_SECONDS:
        return p, []
    closed: Action = TimeUp(plan.questions[p.question].id)
    p, actions = _next_question(plan, answered(p, now), now)
    return p, [closed, *actions]


def _next_question(plan: Plan, p: Progress, now: datetime) -> Step:
    left = plan.seconds - p.used
    actions: list[Action] = []
    for index in range(p.question + 1, len(plan.questions)):
        q = plan.questions[index]
        if left < 1:
            actions.append(Skip(q.id, "not_asked"))
        elif not q.required and left < q.seconds + plan.required_after(index):
            actions.append(Skip(q.id, "skipped"))
        else:
            p = p.model_copy(update={"question": index, "follow_ups": 0})
            p, ask = _ask(p, now, q.id, q.text, False, min(q.seconds, left))
            return p, [*actions, *ask]
    return p.model_copy(update={"status": "finished", "asked_at": None}), [*actions, Finish()]


def _ask(
    p: Progress, now: datetime, question_id: str, text: str, follow_up: bool, seconds: float
) -> Step:
    p = p.model_copy(
        update={"status": "asking", "turn": p.turn + 1, "allowed": seconds, "asked_at": now}
    )
    return p, [Ask(p.turn, question_id, text, follow_up, seconds)]
