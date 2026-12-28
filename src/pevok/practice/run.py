"""Taking a practice interview. Every change is saved before the page hears of it.

Everything here belongs to one account, and every query says which.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from pevok.db.tables import Practice, PracticeAnswer
from pevok.practice.clock import GRACE, Clock, pause, tick
from pevok.practice.questions import BANK, copy_for

SECONDS_EACH = 200
"""About how long one question takes."""
MOST_PRACTICES = 2_000
MOST_ANSWERS = 200
"""In one practice, so one account cannot fill the database."""


class Refused(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def tried(db: AsyncSession, account_id: UUID) -> dict[str, int]:
    """How many practices this person answered each question in."""
    rows = await db.execute(
        select(PracticeAnswer.question_id, func.count(PracticeAnswer.practice_id.distinct()))
        .join(Practice, Practice.id == PracticeAnswer.practice_id)
        .where(Practice.account_id == account_id)
        .group_by(PracticeAnswer.question_id)
    )
    return {question: times for question, times in rows}


async def start(
    db: AsyncSession,
    account_id: UUID,
    title: str,
    level: int,
    question_ids: Sequence[str],
    real: bool = False,
    seconds: int | None = None,
) -> UUID:
    if not question_ids or not set(question_ids) <= BANK.keys():
        raise ValueError("Choose questions that exist")
    made = await db.scalar(
        select(func.count()).select_from(Practice).where(Practice.account_id == account_id)
    )
    if (made or 0) >= MOST_PRACTICES:
        raise Refused("too_many")
    practice = Practice(
        id=uuid4(),
        account_id=account_id,
        title=title,
        level=level,
        real=real,
        questions=[copy_for(q, level) for q in question_ids],
        seconds=seconds or SECONDS_EACH * len(question_ids),
        seen_at=datetime.now(UTC),
    )
    db.add(practice)
    await db.flush()
    return practice.id


async def keep(
    db: AsyncSession, account_id: UUID, question_id: str, text: str, seconds: int
) -> UUID:
    """Saves the one answer someone gave before they had an account."""
    made = await start(db, account_id, "One question", 0, [question_id])
    row = await db.get_one(Practice, made)
    _save(db, row, 0, text, "guest")
    row.used, row.seen_at, row.finished_at = seconds, None, datetime.now(UTC)
    return made


async def read(db: AsyncSession, account_id: UUID, practice_id: UUID) -> Practice:
    """With its answers. A real one whose time ran out meanwhile is finished first."""
    row = await _locked(db, account_id, practice_id)
    if _over(row):
        _finish(row)
    await db.flush()
    found = await db.scalar(
        select(Practice)
        .where(Practice.id == practice_id)
        .options(selectinload(Practice.answers))
        .execution_options(populate_existing=True)
    )
    if found is None:
        raise Refused("not_found")
    return found


async def keep_draft(db: AsyncSession, account_id: UUID, practice_id: UUID, draft: str) -> Practice:
    """The page checks in with the words so far."""
    row = await _locked(db, account_id, practice_id)
    if row.finished_at is None and row.seen_at is not None:
        row.draft = draft
        _count(row)
        if _over(row):
            _finish(row)
    return row


async def pause_it(db: AsyncSession, account_id: UUID, practice_id: UUID, draft: str) -> None:
    row = await _open(db, account_id, practice_id)
    if row.real:
        raise Refused("no_pauses")
    row.draft = draft
    row.used, row.seen_at = pause(Clock(row.used, row.seen_at), datetime.now(UTC))


async def resume(db: AsyncSession, account_id: UUID, practice_id: UUID) -> None:
    row = await _open(db, account_id, practice_id)
    if row.seen_at is None:
        row.seen_at = datetime.now(UTC)


async def answer(
    db: AsyncSession,
    account_id: UUID,
    practice_id: UUID,
    number: int,
    text: str,
    message_id: str,
) -> bool:
    """Saves one try. False when the time was up, so it was not saved."""
    row = await _locked(db, account_id, practice_id)
    if number >= len(row.questions):
        raise Refused("not_this_question")
    if await db.get(PracticeAnswer, (practice_id, message_id)):
        return True
    count = await db.scalar(
        select(func.count())
        .select_from(PracticeAnswer)
        .where(PracticeAnswer.practice_id == practice_id)
    )
    if (count or 0) >= MOST_ANSWERS:
        raise Refused("too_many")
    if row.finished_at is None:
        if _over(row, GRACE):
            _finish(row)
            return False
        if number != row.at:
            raise Refused("not_this_question")
        _count(row)
        row.draft = ""
        if row.real:
            _go_on(row)
    # After the end, trying again is how people learn.
    _save(db, row, number, text, message_id)
    await db.flush()
    return True


async def go_on(db: AsyncSession, account_id: UUID, practice_id: UUID, number: int) -> None:
    """Leaves one question. Naming it makes a second press harmless."""
    row = await _locked(db, account_id, practice_id)
    if row.finished_at is None and row.at == number:
        _count(row)
        row.draft = ""
        _go_on(row)


async def end(db: AsyncSession, account_id: UUID, practice_id: UUID) -> None:
    row = await _locked(db, account_id, practice_id)
    if row.finished_at is None:
        if row.seen_at is not None:
            _count(row)
        _finish(row)


async def remove(db: AsyncSession, account_id: UUID, practice_id: UUID) -> None:
    await db.delete(await _locked(db, account_id, practice_id))


async def remove_all(db: AsyncSession, account_id: UUID) -> None:
    await db.execute(delete(Practice).where(Practice.account_id == account_id))


async def everything(db: AsyncSession, account_id: UUID) -> list[Practice]:
    rows = await db.scalars(
        select(Practice)
        .where(Practice.account_id == account_id)
        .options(selectinload(Practice.answers))
        .order_by(Practice.created_at)
        .limit(MOST_PRACTICES)
    )
    return list(rows)


async def answered(db: AsyncSession, practice_ids: Sequence[UUID]) -> dict[UUID, int]:
    """How many different questions were answered in each."""
    rows = await db.execute(
        select(PracticeAnswer.practice_id, func.count(PracticeAnswer.number.distinct()))
        .where(PracticeAnswer.practice_id.in_(practice_ids))
        .group_by(PracticeAnswer.practice_id)
    )
    return {practice: count for practice, count in rows}


async def times(db: AsyncSession, account_id: UUID, days: int) -> list[tuple[datetime, float]]:
    """When this person practised lately, and for how many seconds."""
    since = datetime.now(UTC) - timedelta(days=days)
    rows = await db.execute(
        select(Practice.created_at, Practice.used)
        .where(Practice.account_id == account_id, Practice.created_at >= since)
        .order_by(Practice.created_at)
        .limit(MOST_PRACTICES)
    )
    return [(at, used) for at, used in rows]


async def _locked(db: AsyncSession, account_id: UUID, practice_id: UUID) -> Practice:
    row = await db.scalar(
        select(Practice)
        .where(Practice.id == practice_id, Practice.account_id == account_id)
        .with_for_update()
    )
    if row is None:
        raise Refused("not_found")
    return row


async def _open(db: AsyncSession, account_id: UUID, practice_id: UUID) -> Practice:
    row = await _locked(db, account_id, practice_id)
    if row.finished_at is not None:
        raise Refused("already_finished")
    return row


def _count(row: Practice) -> None:
    row.used, row.seen_at = tick(Clock(row.used, row.seen_at), datetime.now(UTC), row.real)


def _over(row: Practice, grace: int = 0) -> bool:
    if not row.real or row.finished_at is not None:
        return False
    now = tick(Clock(row.used, row.seen_at), datetime.now(UTC), real=True)
    return now.used >= row.seconds + grace


def _go_on(row: Practice) -> None:
    if row.at + 1 < len(row.questions):
        row.at += 1
    else:
        _finish(row)


def _finish(row: Practice) -> None:
    if _over(row):
        row.used = row.seconds
    row.seen_at, row.draft, row.finished_at = None, "", datetime.now(UTC)


def _save(db: AsyncSession, row: Practice, number: int, text: str, message_id: str) -> None:
    db.add(
        PracticeAnswer(
            practice_id=row.id,
            message_id=message_id,
            number=number,
            question_id=row.questions[number]["id"],
            text=text,
        )
    )
