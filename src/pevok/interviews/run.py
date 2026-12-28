"""Carries out what the conductor decides, and saves it.

Every change locks the interview first, so two workers or a resent message can
never move it twice. All times come from the database, so there is one clock.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.engine import Sessions
from pevok.db.query import Query
from pevok.db.tables import AnswerMessage, Event, Interview
from pevok.events.log import append
from pevok.interviews import conductor
from pevok.interviews.conductor import GRACE_SECONDS, Action, Ask, Finish, Plan, Progress, Skip
from pevok.interviews.follow_up import Exchange, FollowUps
from pevok.jobs.queue import enqueue

log = logging.getLogger(__name__)

NEXT_STEP = "interview.next_step"
TIME_UP = "interview.time_up"
KEEP_OPEN = timedelta(hours=1)


class Refused(Exception):
    """`code` is safe to show on the candidate's screen."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class TooEarly(Exception):
    """The alarm rang before the time was up. The job runs again."""


async def begin(db: AsyncSession, interview_id: UUID) -> None:
    """Shows the first question. Asking again changes nothing."""
    row, plan, progress, now = await _lock(db, interview_id)
    if progress.status == "ready":
        # Someone who started in time may finish, even if the link expires meanwhile.
        row.expires_at = max(row.expires_at, now + timedelta(seconds=plan.seconds) + KEEP_OPEN)
    await _apply(db, row, *conductor.start(plan, progress, now))


async def submit_answer(
    db: AsyncSession, interview_id: UUID, message_id: str, turn: int, text: str
) -> int:
    """Saves an answer in the caller's transaction and returns its event number.

    Confirm it to the candidate only after that transaction is committed.
    """
    row, plan, progress, now = await _lock(db, interview_id)

    earlier = await db.get(AnswerMessage, (interview_id, message_id))
    if earlier is not None:
        if (earlier.turn, earlier.text) != (turn, text):
            raise Refused("message_id_reused")
        return earlier.seq

    if progress.status == "finished" or row.expires_at <= now:
        raise Refused("interview_closed")
    if progress.status != "asking" or progress.turn != turn or progress.asked_at is None:
        raise Refused("not_this_question")
    if (now - progress.asked_at).total_seconds() > progress.allowed + GRACE_SECONDS:
        raise Refused("time_up")

    data = {
        "message_id": message_id,
        "turn": turn,
        "question_id": plan.questions[progress.question].id,
        "text": text,
    }
    seq = await append(db, interview_id, "answer", data, "candidate")
    db.add(AnswerMessage(interview_id=interview_id, seq=seq, **data))

    progress = conductor.answered(progress, now)
    if conductor.may_follow_up(plan, progress):
        # The AI may need a while, so a worker continues from here. The clock is stopped.
        await _apply(db, row, progress, [])
        await enqueue(db, NEXT_STEP, _job(interview_id, turn), f"{interview_id}:{turn}")
    else:
        await _apply(db, row, *conductor.move_on(plan, progress, now, None))
    return seq


def handlers(
    sessions: Sessions, follow_ups: FollowUps | None
) -> dict[str, Callable[[dict[str, Any]], Awaitable[None]]]:
    """The saved jobs of an interview. Each one is safe to run twice."""

    async def next_step(job: dict[str, Any]) -> None:
        interview_id, turn = UUID(job["interview_id"]), job["turn"]
        async with sessions() as db:
            row = await db.get_one(Interview, interview_id)
            plan, progress = _read(row)
            exchange = await _exchange(db, interview_id, plan.questions[progress.question].id)
        if progress.status != "thinking" or progress.turn != turn:
            return

        # No database connection is held while the AI thinks.
        words, failed = None, False
        if follow_ups is not None:
            try:
                words = await follow_ups.suggest(plan.questions[progress.question], exchange)
            except Exception as error:
                # The candidate must never be stuck because of the AI, so go on without it.
                log.warning("No follow-up for %s: %s", interview_id, type(error).__name__)
                failed = True

        async with sessions.begin() as db:
            row, plan, progress, now = await _lock(db, interview_id)
            if progress.status != "thinking" or progress.turn != turn:
                return
            if failed:
                await append(db, interview_id, "follow_up_failed", {"turn": turn}, "employer")
            await _apply(db, row, *conductor.move_on(plan, progress, now, words))

    async def time_up(job: dict[str, Any]) -> None:
        async with sessions.begin() as db:
            row, plan, progress, now = await _lock(db, UUID(job["interview_id"]))
            after, actions = conductor.time_up(plan, progress, job["turn"], now)
            if not actions and progress.status == "asking" and progress.turn == job["turn"]:
                raise TooEarly
            await _apply(db, row, after, actions)

    return {NEXT_STEP: next_step, TIME_UP: time_up}


def _job(interview_id: UUID, turn: int) -> dict[str, Any]:
    return {"interview_id": str(interview_id), "turn": turn}


def _read(row: Interview) -> tuple[Plan, Progress]:
    return Plan.model_validate(row.plan), Progress.model_validate(row.progress)


async def _lock(db: AsyncSession, interview_id: UUID) -> tuple[Interview, Plan, Progress, datetime]:
    row = await db.get(Interview, interview_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise Refused("interview_closed")
    now = (await db.execute(select(func.clock_timestamp()))).scalar_one()
    return row, *_read(row), now


async def _exchange(db: AsyncSession, interview_id: UUID, question_id: str) -> list[Exchange]:
    """What was asked and answered on this question, and nothing from any other one."""
    events = await (
        Query(Event)
        .filter(interview_id=interview_id, kind__in=["question", "answer"])
        .order_by("seq")
        .list(db, limit=1_000)
    )
    mine = [e for e in events if e.data["question_id"] == question_id]
    said = {e.data["turn"]: e.data["text"] for e in mine if e.kind == "answer"}
    return [
        Exchange(asked=e.data["text"], said=said[e.data["turn"]])
        for e in mine
        if e.kind == "question" and e.data["turn"] in said
    ]


async def _apply(
    db: AsyncSession, row: Interview, progress: Progress, actions: list[Action]
) -> None:
    for action in actions:
        match action:
            case Ask(turn, question_id, text, follow_up, seconds):
                data = {
                    "turn": turn,
                    "question_id": question_id,
                    "text": text,
                    "follow_up": follow_up,
                    "seconds": seconds,
                }
                await append(db, row.id, "question", data, "candidate")
                alarm = timedelta(seconds=seconds + GRACE_SECONDS + 1)
                await enqueue(db, TIME_UP, _job(row.id, turn), f"{row.id}:{turn}", alarm)
            case Skip(question_id, why):
                await append(db, row.id, why, {"question_id": question_id}, "employer")
            case conductor.TimeUp(question_id):
                await append(db, row.id, "time_up", {"question_id": question_id}, "candidate")
            case Finish():
                await append(db, row.id, "finished", {}, "candidate")
    row.progress = progress.model_dump(mode="json")
    await db.flush()
