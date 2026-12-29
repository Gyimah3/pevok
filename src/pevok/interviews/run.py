"""Carries out what the conductor decides, and saves it.

Every change locks the interview first, so two workers or a resent message can
never move it twice. All times come from the database, so there is one clock.
"""

import logging
from collections.abc import Awaitable, Callable, Collection
from datetime import datetime, timedelta
from typing import Any, NamedTuple
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.engine import Sessions
from pevok.db.query import Query
from pevok.db.tables import AnswerMessage, Event, Interview, Job
from pevok.events.log import append
from pevok.interviews import conductor
from pevok.interviews.conductor import GRACE_SECONDS, Action, Ask, Finish, Plan, Progress, Skip
from pevok.interviews.follow_up import FollowUps
from pevok.interviews.harness import notebook
from pevok.jobs.queue import enqueue

log = logging.getLogger(__name__)

NEXT_STEP = "interview.next_step"
REVIEW = "interview.review"
"""Reads an answer that nobody waits for, only to look for proof in it."""
TIME_UP = "interview.time_up"
KEEP_OPEN = timedelta(hours=1)


class Refused(Exception):
    """`code` is safe to show on the candidate's screen."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Now(NamedTuple):
    """The open question, and how many seconds are left for it."""

    turn: int
    left: float


async def begin(db: AsyncSession, interview_id: UUID) -> None:
    """Shows the first question. Asking again changes nothing."""
    row, plan, progress, now = await _lock(db, interview_id)
    if progress.status != "ready":
        return
    if row.agreed_at is None:
        raise Refused("agree_first")
    if row.extra_time:
        plan = plan.with_extra_time()
        row.plan = plan.model_dump(mode="json")
    # Someone who started in time may finish, even if the link expires meanwhile.
    row.expires_at = max(row.expires_at, now + timedelta(seconds=plan.seconds) + KEEP_OPEN)
    await _apply(db, row, *conductor.start(plan, progress, now))


async def arrive(db: AsyncSession, interview_id: UUID) -> Now | None:
    """Call when a live connection opens. Gives back time lost while offline."""
    row, plan, progress, now = await _lock(db, interview_id)
    progress, actions = conductor.came_back(plan, progress, row.last_seen_at, now)
    row.last_seen_at = now
    await _apply(db, row, progress, actions)
    if progress.asked_at is None:
        return None
    used = (now - progress.asked_at).total_seconds()
    return Now(progress.turn, max(progress.allowed - used, 0))


async def still_here(db: AsyncSession, interview_id: UUID) -> None:
    await db.execute(
        update(Interview)
        .where(Interview.id == interview_id)
        .values(last_seen_at=func.clock_timestamp())
    )


async def pass_on(db: AsyncSession, interview_id: UUID, turn: int) -> None:
    """The candidate leaves the open question."""
    row, plan, progress, now = await _lock(db, interview_id)
    if progress.status != "asking" or progress.turn != turn:
        raise Refused("not_this_question")
    await _apply(db, row, *conductor.pass_on(plan, progress, now))


async def end(db: AsyncSession, interview_id: UUID) -> None:
    """The candidate stops early."""
    row, plan, progress, _ = await _lock(db, interview_id)
    if progress.status == "thinking":
        await _read_later(db, interview_id, progress)
    await _apply(db, row, *conductor.end(plan, progress))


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
        await _read_later(db, interview_id, progress)
        await _apply(db, row, *conductor.move_on(plan, progress, now, None))
    return seq


def handlers(
    sessions: Sessions, follow_ups: FollowUps | None
) -> dict[str, Callable[[dict[str, Any]], Awaitable[None]]]:
    """The saved jobs of an interview. Each one is safe to run twice."""

    async def next_step(job: dict[str, Any]) -> None:
        interview_id, turn = UUID(job["interview_id"]), job["turn"]
        async with sessions() as db:
            row = await db.get(Interview, interview_id)
            if row is None:
                return  # It was deleted.
            plan, progress = _read(row)
            agreed = row.agreed_ai
            if progress.status != "thinking" or progress.turn != turn:
                return
            book = await notebook(db, interview_id, plan, progress)

        # No database connection is held while the AI thinks.
        reply, failed = None, False
        if follow_ups is not None:
            try:
                question = book.before_model()
                if question.points:
                    reply = await follow_ups.suggest(question, book.exchange(), agreed)
            except Exception as error:
                # The candidate must never be stuck because of the AI, so go on without it.
                log.warning("No follow-up for %s: %s", interview_id, type(error).__name__)
                failed = True

        async with sessions.begin() as db:
            if await db.get(Interview, interview_id, with_for_update=True) is None:
                return
            row, plan, progress, now = await _lock(db, interview_id)
            if progress.status != "thinking" or progress.turn != turn:
                return
            review = book.review(reply)
            if review.record:
                await append(db, interview_id, "lead_review", review.record, "employer")
            if review.probe is not None:
                probe = {"turn": turn, "asked": review.probe}
                await append(db, interview_id, "prepared_asked", probe, "employer")
            if reason := review.blocked:
                await append(
                    db,
                    interview_id,
                    "follow_up_blocked",
                    {"turn": turn, "reason": reason},
                    "employer",
                )
            if failed:
                await append(db, interview_id, "follow_up_failed", {"turn": turn}, "employer")
                await _read_later(db, interview_id, progress)
            step = conductor.move_on(plan, progress, now, review.words, review.easier)
            await _apply(db, row, *step)

    async def review(job: dict[str, Any]) -> None:
        """If the AI fails, the worker tries again later."""
        interview_id, turn = UUID(job["interview_id"]), job["turn"]
        if follow_ups is None:
            return
        async with sessions() as db:
            row = await db.get(Interview, interview_id)
            if row is None or await _was_read(db, interview_id, turn):
                return
            plan, progress = _read(row)
            then = {"question": job["question"], "turn": turn, "status": "thinking"}
            book = await notebook(db, interview_id, plan, progress.model_copy(update=then))
            agreed = row.agreed_ai

        reply = await follow_ups.suggest(book.before_model(), book.exchange(), agreed)
        found = book.review(reply).record
        if found is None:
            return
        async with sessions.begin() as db:
            # The lock keeps two workers from saving it twice.
            if await db.get(Interview, interview_id, with_for_update=True) is None:
                return  # It was deleted.
            if not await _was_read(db, interview_id, turn):
                await append(db, interview_id, "lead_review", {**found, "asked": None}, "employer")

    async def time_up(job: dict[str, Any]) -> None:
        interview_id = UUID(job["interview_id"])
        async with sessions.begin() as db:
            if await db.get(Interview, interview_id, with_for_update=True) is None:
                return  # It was deleted.
            row, plan, progress, now = await _lock(db, interview_id)
            seen, turn = row.last_seen_at, job["turn"]
            after, actions = conductor.time_up(plan, progress, turn, now, seen)
            if not actions and progress.status == "asking" and progress.turn == turn:
                # Time was given back for a lost connection, so ring again later.
                await _set_alarm(db, row.id, turn, conductor.closes_at(progress, now, seen) - now)
                return
            await _apply(db, row, after, actions)

    return {NEXT_STEP: next_step, REVIEW: review, TIME_UP: time_up}


async def _read_later(db: AsyncSession, interview_id: UUID, progress: Progress) -> None:
    """Call before moving on, while `progress` still points at the answer."""
    job = _job(interview_id, progress.turn) | {"question": progress.question}
    await enqueue(db, REVIEW, job, f"{interview_id}:{progress.turn}")


async def still_reading(db: AsyncSession, interview_id: UUID, turns: Collection[int]) -> set[int]:
    """Which of these answers an AI will still read, now or on another try."""
    if not turns:
        return set()
    keys = {f"{interview_id}:{turn}": turn for turn in turns}
    waiting = await db.scalars(
        select(Job.unique_key).where(
            Job.kind.in_([NEXT_STEP, REVIEW]),
            Job.unique_key.in_(keys),
            Job.status.in_(["queued", "running"]),
        )
    )
    return {keys[key] for key in waiting}


async def _was_read(db: AsyncSession, interview_id: UUID, turn: int) -> bool:
    found = Query(Event).filter(interview_id=interview_id, kind="lead_review")
    # At most 50 areas x 4 turns.
    return any(e.data["turn"] == turn for e in await found.list(db, limit=200))


async def _set_alarm(db: AsyncSession, interview_id: UUID, turn: int, after: timedelta) -> None:
    after = max(after, timedelta(0)) + timedelta(seconds=1)
    await enqueue(db, TIME_UP, _job(interview_id, turn), str(uuid4()), after)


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


async def _apply(
    db: AsyncSession, row: Interview, progress: Progress, actions: list[Action]
) -> None:
    for action in actions:
        match action:
            case Ask(turn, number, question_id, text, follow_up, seconds, easier):
                data = {
                    "turn": turn,
                    "number": number,
                    "question_id": question_id,
                    "text": text,
                    "follow_up": follow_up,
                    "seconds": seconds,
                } | ({"easier": True} if easier else {})
                await append(db, row.id, "question", data, "candidate")
                alarm = timedelta(seconds=seconds + GRACE_SECONDS)
                await _set_alarm(db, row.id, turn, alarm)
            case Skip(question_id, why):
                await append(db, row.id, why, {"question_id": question_id}, "employer")
            case conductor.TimeUp(question_id):
                await append(db, row.id, "time_up", {"question_id": question_id}, "candidate")
            case conductor.Pass(question_id):
                await append(db, row.id, "passed", {"question_id": question_id}, "candidate")
            case Finish(early):
                await append(db, row.id, "finished", {"early": early}, "candidate")
                row.finished_at = func.now()
    row.progress = progress.model_dump(mode="json")
    await db.flush()
