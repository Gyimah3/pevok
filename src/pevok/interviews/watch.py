"""What a person sees while an interview goes on, and the hints they may give the AI.

Everything here comes from the saved record. Words the candidate has not sent are not in it:
those only pass through `realtime`, and only while the candidate sees that someone watches.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.query import Query
from pevok.db.tables import Change, Event, Interview, Watcher
from pevok.events.changes import note
from pevok.events.log import append
from pevok.interviews import conductor
from pevok.interviews.conductor import AWAY_AFTER, Plan, Progress
from pevok.interviews.harness import HINTS_FROM, MOST_HINTS, numbered
from pevok.interviews.question_checks import private, unfair
from pevok.interviews.run import Refused

MOST_LIVE = 50
STILL_LISTED = timedelta(minutes=10)
"""Someone who lost their connection stays on the page this long."""
WATCHER_GONE = timedelta(seconds=12)
"""A watcher whose computer vanished stops counting after this."""
ONE_SITTING = timedelta(minutes=30)
MOST_STEPS = 30


class PointShown(BaseModel):
    text: str
    state: Literal["shown", "asked", "not_yet"]
    words: str = ""
    """The candidate's own words that show it."""


class HintShown(BaseModel):
    text: str
    state: Literal["waiting", "asked", "answered", "not_used"]


class QuestionShown(BaseModel):
    id: str
    text: str
    points: list[PointShown]
    hints: list[HintShown]


class LiveCard(BaseModel):
    id: UUID
    name: str
    title: str
    company: str
    number: int
    questions: int
    question: str | None
    """The employer's own words. A follow-up may repeat what the candidate said."""
    left: float
    """Seconds left of the whole interview."""
    running: bool
    """Whether the clock goes down now."""
    away: int | None
    """Seconds since the connection was lost, if it is."""
    asked_for_person: bool


class OpenQuestion(BaseModel):
    turn: int
    text: str
    follow_up: bool
    left: float


class Turn(BaseModel):
    asked: str
    answer: str | None
    follow_up: bool


class Step(BaseModel):
    at: datetime
    kind: str
    number: int | None = None


class View(BaseModel):
    """The whole watch page, except the words that are not sent yet."""

    type: Literal["view"] = "view"
    name: str
    title: str
    company: str
    number: int
    questions: int
    question: OpenQuestion | None
    left: float
    online: bool
    finished: bool
    asked_for_person: bool
    said: list[Turn]
    shown: list[QuestionShown]
    steps: list[Step]
    no_hint: str | None
    """Why a hint cannot be used now, if it cannot."""


def _going_on() -> tuple[ColumnElement[bool], ...]:
    """Only people who were told before they agreed that someone may watch."""
    return (
        Interview.plan["watch"].astext == "true",
        Interview.finished_at.is_(None),
        Interview.agreed_at.is_not(None),
        func.coalesce(Interview.progress["status"].astext, "ready") != "ready",
        Interview.last_seen_at > func.now() - STILL_LISTED,
    )


async def going_on(db: AsyncSession) -> list[LiveCard]:
    rows = (
        await Query(Interview).filter(*_going_on()).order_by("created_at").list(db, limit=MOST_LIVE)
    )
    now = await _now(db)
    return [_card(row, now) for row in rows]


async def count_going_on(db: AsyncSession) -> int:
    query = select(func.count()).select_from(Interview).where(*_going_on())
    return (await db.execute(query)).scalar_one()


def _card(row: Interview, now: datetime) -> LiveCard:
    plan, progress = _read(row)
    away = _away(row, now)
    return LiveCard(
        id=row.id,
        name=row.name or row.email,
        title=plan.title,
        company=plan.company,
        number=progress.question + 1,
        questions=len(plan.questions),
        question=plan.questions[progress.question].text if progress.status == "asking" else None,
        left=_left(plan, progress, now),
        running=progress.status == "asking" and away is None,
        away=away,
        asked_for_person=_wants_person(row),
    )


def view_of(row: Interview, events: Sequence[Event], now: datetime) -> View:
    plan, progress = _read(row)
    asked = {e.data["turn"]: e.data for e in events if e.kind == "question"}
    answers = {e.data["turn"]: e.data["text"] for e in events if e.kind == "answer"}
    question = None
    if progress.status == "asking" and progress.asked_at and progress.turn in asked:
        used = (now - progress.asked_at).total_seconds()
        data = asked[progress.turn]
        question = OpenQuestion(
            turn=progress.turn,
            text=data["text"],
            follow_up=data["follow_up"],
            left=max(progress.allowed - used, 0),
        )
    return View(
        name=row.name or row.email,
        title=plan.title,
        company=plan.company,
        number=progress.question + 1,
        questions=len(plan.questions),
        question=question,
        left=_left(plan, progress, now),
        online=_away(row, now) is None,
        finished=progress.status == "finished",
        asked_for_person=_wants_person(row),
        said=[
            Turn(asked=q["text"], answer=answers.get(turn), follow_up=q["follow_up"])
            for turn, q in asked.items()
        ],
        shown=shown_so_far(plan, events),
        steps=_steps(plan, events),
        no_hint=no_hint(row, now),
    )


def shown_so_far(plan: Plan, events: Sequence[Event]) -> list[QuestionShown]:
    """Which points have proof in the candidate's own words. Never a score."""
    said = {e.seq: e.data["text"] for e in events if e.kind == "answer"}
    question_of = {e.data["turn"]: e.data["question_id"] for e in events if e.kind == "question"}
    current = next((e.data["question_id"] for e in reversed(events) if e.kind == "question"), None)
    over = any(e.kind == "finished" for e in events)
    shown = []
    for q in plan.questions:
        words: dict[int, str] = {}
        asked: set[int] = set()
        for event in events:
            if (
                event.kind not in ("lead_review", "prepared_asked")
                or question_of.get(event.data["turn"]) != q.id
            ):
                continue
            asked.add(event.data["asked"])
            for proof in event.data.get("covered", []):
                answer = said.get(proof["answer_seq"], "")
                words[proof["point"]] = answer[proof["start"] : proof["end"]]
        given = [
            e.data["text"] for e in events if e.kind == "hint" and e.data["question_id"] == q.id
        ]
        hints = []
        for n, text in enumerate(given, HINTS_FROM):
            state: Literal["waiting", "asked", "answered", "not_used"] = "waiting"
            if n in asked:
                state = "asked"
            elif n in words:
                state = "answered"
            elif over or current != q.id:
                state = "not_used"
            hints.append(HintShown(text=text, state=state))
        shown.append(
            QuestionShown(
                id=q.id,
                text=q.text,
                points=[
                    PointShown(
                        text=text,
                        state="shown" if n in words else "asked" if n in asked else "not_yet",
                        words=words.get(n, ""),
                    )
                    for n, text in numbered(q).items()
                ],
                hints=hints,
            )
        )
    return shown


STEPS = {"answer", "time_up", "passed", "skipped", "hint", "follow_up_failed", "finished"}


def _steps(plan: Plan, events: Sequence[Event]) -> list[Step]:
    """What happened, newest first."""
    numbers = {q.id: n for n, q in enumerate(plan.questions, 1)}
    steps = []
    for e in events:
        if e.kind == "question":
            kind = "follow_up" if e.data["follow_up"] else "question"
        elif e.kind in STEPS:
            kind = e.kind
        else:
            continue
        number = numbers.get(e.data.get("question_id", ""))
        steps.append(Step(at=e.created_at, kind=kind, number=number))
    return steps[: -MOST_STEPS - 1 : -1]


# Who is watching


async def start_watching(db: AsyncSession, interview_id: UUID, by: str, name: str) -> UUID:
    """The candidate sees the sign as soon as this is saved."""
    row = await db.get(Interview, interview_id)
    if row is None:
        raise Refused("not_found")
    plan, progress = _read(row)
    if not plan.watch:
        raise Refused("not_told")
    if progress.status in ("ready", "finished"):
        raise Refused("not_going_on")
    now = await _now(db)
    await db.execute(delete(Watcher).where(Watcher.last_seen_at < now - WATCHER_GONE))
    watcher = Watcher(
        id=uuid4(), interview_id=interview_id, account=by, name=name, last_seen_at=now
    )
    db.add(watcher)
    # A dropped line comes back by itself, so one sitting is one line in the log.
    latest = (
        await Query(Change)
        .filter(subject_id=interview_id, action="watched", by=by)
        .order_by("-id")
        .first(db)
    )
    if latest is None or latest.at < now - ONE_SITTING:
        note(db, by, "watched", interview_id, plan.title)
    return watcher.id


async def still_watching(db: AsyncSession, watcher: UUID) -> bool:
    """False when it was cleaned up meanwhile. Then the candidate no longer sees a sign."""
    seen = update(Watcher).where(Watcher.id == watcher).values(last_seen_at=func.clock_timestamp())
    return await db.scalar(seen.returning(Watcher.id)) is not None


async def stop_watching(db: AsyncSession, watcher: UUID) -> None:
    await db.execute(delete(Watcher).where(Watcher.id == watcher))


async def watchers(db: AsyncSession, interview_id: UUID) -> list[tuple[UUID, str, str]]:
    """Each open watch page: its id, whose it is, and their first name."""
    query = select(Watcher.id, Watcher.account, Watcher.name).where(
        Watcher.interview_id == interview_id,
        Watcher.last_seen_at > func.now() - WATCHER_GONE,
    )
    rows = await db.execute(query.order_by(Watcher.id))
    return [(uid, account, name) for uid, account, name in rows]


def sign_of(found: Sequence[tuple[UUID, str, str]]) -> list[str]:
    """The names a candidate sees. Two pages of one person count once."""
    return sorted({account: name for _, account, name in found}.values())


# Hints


def no_hint(row: Interview, now: datetime) -> str | None:
    plan, progress = _read(row)
    if not plan.watch:
        return "not_told"
    if not row.agreed_ai:
        return "no_ai"
    if progress.status == "asking":
        progress = conductor.answered(progress, now)
    elif progress.status == "thinking":
        # The AI already has its notes. Only a follow-up after this one can use a hint.
        progress = progress.model_copy(update={"follow_ups": progress.follow_ups + 1})
    if progress.status != "thinking" or not conductor.may_follow_up(plan, progress):
        return "no_room"
    return None


async def give_hint(
    db: AsyncSession, interview_id: UUID, question: str, text: str, by: str
) -> None:
    """One more thing the AI may ask about in this question, while it is the open one.

    It becomes a point like the others, so our code still decides whether it is asked, and the
    AI's question still passes every check. The candidate never receives it.
    """
    row = await db.get(Interview, interview_id, with_for_update=True)
    if row is None:
        raise Refused("not_found")
    plan, progress = _read(row)
    if progress.question >= 0 and plan.questions[progress.question].id != question:
        raise Refused("next_question")
    if reason := no_hint(row, await _now(db)):
        raise Refused(reason)
    if unfair(text) or private(text):
        raise Refused("unfair_hint")
    given = await Query(Event).filter(interview_id=interview_id, kind="hint").list(db, limit=200)
    if sum(e.data["question_id"] == question for e in given) >= MOST_HINTS:
        raise Refused("enough_hints")
    data: dict[str, Any] = {"question_id": question, "text": text, "by": by}
    await append(db, interview_id, "hint", data, "employer")
    note(db, by, "hint_sent", interview_id, plan.title)


# Small parts


def _read(row: Interview) -> tuple[Plan, Progress]:
    return Plan.model_validate(row.plan), Progress.model_validate(row.progress)


def _left(plan: Plan, progress: Progress, now: datetime) -> float:
    used = progress.used
    if progress.asked_at:
        used += min(max((now - progress.asked_at).total_seconds(), 0), progress.allowed)
    return max(plan.seconds - used, 0)


def _away(row: Interview, now: datetime) -> int | None:
    if row.last_seen_at is None:
        return None
    gone = int((now - row.last_seen_at).total_seconds())
    return gone if gone >= AWAY_AFTER else None


def _wants_person(row: Interview) -> bool:
    return row.person_asked_at is not None and row.person_arranged_at is None


async def _now(db: AsyncSession) -> datetime:
    now: datetime = (await db.execute(select(func.clock_timestamp()))).scalar_one()
    return now
