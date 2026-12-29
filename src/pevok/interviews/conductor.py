"""Decides what happens next in an interview: the order, the clock and the skipping.

Plain rules with no database and no AI, so every decision can be tested and explained.
The AI may only suggest the words of a follow-up question.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

GRACE_SECONDS = 5
"""Extra time for an answer that was sent at the last moment on a slow connection."""
AWAY_LIMIT = 120
"""Seconds given back in total to a candidate whose connection drops."""
AWAY_AFTER = 10
"""Seconds without a sign of life before a candidate counts as offline."""


MOST_IMPORTANT = 5


class Important(BaseModel):
    """One point the employer cares about most, by its question and its exact words."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str = Field(min_length=1, max_length=100)
    point: str = Field(min_length=1, max_length=2_000)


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
    deeper: dict[str, str] = Field(default={}, max_length=20)
    """For each point, a question ready for when the AI has none. The candidate never sees these
    before they are asked."""


class Plan(BaseModel):
    """The questions, copied into each interview so later edits cannot change it."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)

    seconds: int = Field(ge=30, le=4 * 3600)
    follow_up_seconds: int = Field(default=60, ge=15, le=600)
    questions: list[PlanQuestion] = Field(min_length=1, max_length=50)
    important: list[Important] = Field(default=[], max_length=MOST_IMPORTANT)
    """What the report shows first. Empty for everyone invited before this existed."""
    watch: bool = False
    """Whether a person may watch. The candidate is told before they agree. Off for everyone
    invited before this existed, because nobody told them."""

    @model_validator(mode="after")
    def _can_work(self) -> Self:
        if len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("Every question needs its own id")
        if self.required_after(-1) > self.seconds:
            raise ValueError("The required questions need more time than the interview has")
        return self

    def with_extra_time(self) -> "Plan":
        """Half as much time again, for a candidate who needs it."""

        def longer(seconds: int) -> int:
            return seconds * 3 // 2

        return self.model_copy(
            update={
                "seconds": longer(self.seconds),
                "follow_up_seconds": longer(self.follow_up_seconds),
                "questions": [
                    q.model_copy(update={"seconds": longer(q.seconds)}) for q in self.questions
                ],
            }
        )

    def required_after(self, index: int) -> int:
        return sum(q.seconds for q in self.questions[index + 1 :] if q.required)


class Progress(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: Literal["ready", "asking", "thinking", "waiting", "finished"] = "ready"
    """`waiting` means the time ran out while the candidate was offline."""
    turn: int = 0
    """Goes up with every question and follow-up shown."""
    question: int = -1
    follow_ups: int = 0
    used: float = 0
    """Seconds the candidate has used. Waiting for the AI does not count."""
    allowed: float = 0
    asked_at: datetime | None = None
    credited: float = 0
    """Seconds given back so far for lost connections."""


@dataclass(frozen=True)
class Ask:
    turn: int
    number: int
    question_id: str
    text: str
    follow_up: bool
    seconds: float
    easier: bool = False
    """After "I don't know": a related question, and leaving it is fine."""


@dataclass(frozen=True)
class Skip:
    question_id: str
    why: Literal["skipped", "not_asked"]


@dataclass(frozen=True)
class TimeUp:
    question_id: str


@dataclass(frozen=True)
class Pass:
    """The candidate chose to leave a question."""

    question_id: str


@dataclass(frozen=True)
class Finish:
    early: bool = False


Action = Ask | Skip | TimeUp | Pass | Finish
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


def move_on(
    plan: Plan, p: Progress, now: datetime, follow_up: str | None, easier: bool = False
) -> Step:
    if follow_up is None or not may_follow_up(plan, p):
        return _next_question(plan, p, now)
    p = p.model_copy(update={"follow_ups": p.follow_ups + 1})
    question_id = plan.questions[p.question].id
    return _ask(p, now, question_id, follow_up, True, plan.follow_up_seconds, easier)


def time_up(plan: Plan, p: Progress, turn: int, now: datetime, last_seen: datetime | None) -> Step:
    """Closes the open question when its time is over, or does nothing if it is not."""
    if p.status != "asking" or p.turn != turn or p.asked_at is None:
        return p, []
    if now < closes_at(p, now, last_seen):
        return p, []
    closed: Action = TimeUp(plan.questions[p.question].id)
    p = answered(p, now)
    if is_away(now, last_seen):
        # Nobody is there to read the next question, so it waits for them unseen.
        return p.model_copy(update={"status": "waiting"}), [closed]
    p, actions = _next_question(plan, p, now)
    return p, [closed, *actions]


def closes_at(p: Progress, now: datetime, last_seen: datetime | None) -> datetime:
    """When the open question ends, if nothing changes."""
    if p.asked_at is None:
        raise ValueError("No question is open")
    away = AWAY_LIMIT - p.credited if is_away(now, last_seen) else 0
    ends = p.asked_at + timedelta(seconds=p.allowed + GRACE_SECONDS)
    return ends + timedelta(seconds=min(away, _lost(p, now, last_seen)) if away else 0)


def is_away(now: datetime, last_seen: datetime | None) -> bool:
    return last_seen is not None and (now - last_seen).total_seconds() >= AWAY_AFTER


def came_back(plan: Plan, p: Progress, last_seen: datetime | None, now: datetime) -> Step:
    """Gives back the time lost offline, up to the limit."""
    if p.status == "waiting":
        return _next_question(plan, p, now)
    if p.status != "asking" or p.asked_at is None:
        return p, []
    lost = min(_lost(p, now, last_seen), AWAY_LIMIT - p.credited)
    given = p.asked_at + timedelta(seconds=lost)
    return p.model_copy(update={"asked_at": given, "credited": p.credited + lost}), []


def _lost(p: Progress, now: datetime, last_seen: datetime | None) -> float:
    if last_seen is None or p.asked_at is None:
        return 0
    return max((now - max(last_seen, p.asked_at)).total_seconds(), 0)


def pass_on(plan: Plan, p: Progress, now: datetime) -> Step:
    passed: Action = Pass(plan.questions[p.question].id)
    p, actions = _next_question(plan, answered(p, now), now)
    return p, [passed, *actions]


def end(plan: Plan, p: Progress) -> Step:
    """The candidate stops. What was answered so far is kept."""
    if p.status in ("ready", "finished"):
        return p, []
    rest: list[Action] = [Skip(q.id, "not_asked") for q in plan.questions[p.question + 1 :]]
    p = p.model_copy(update={"status": "finished", "asked_at": None})
    return p, [*rest, Finish(early=True)]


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
    p: Progress,
    now: datetime,
    question_id: str,
    text: str,
    follow_up: bool,
    seconds: float,
    easier: bool = False,
) -> Step:
    p = p.model_copy(
        update={"status": "asking", "turn": p.turn + 1, "allowed": seconds, "asked_at": now}
    )
    return p, [Ask(p.turn, p.question + 1, question_id, text, follow_up, seconds, easier)]
