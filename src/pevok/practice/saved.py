"""Answers someone keeps to learn from."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.query import where
from pevok.db.tables import Practice, PracticeAnswer, SavedAnswer
from pevok.practice.run import Refused

MOST_SAVED = 1_000


async def save(
    db: AsyncSession, account_id: UUID, practice_id: UUID, message_id: str
) -> SavedAnswer:
    """Saving the same answer twice keeps one."""
    found = (
        await db.execute(
            select(Practice, PracticeAnswer)
            .join(PracticeAnswer, PracticeAnswer.practice_id == Practice.id)
            .where(
                Practice.id == practice_id,
                Practice.account_id == account_id,
                PracticeAnswer.message_id == message_id,
            )
        )
    ).one_or_none()
    if found is None:
        raise Refused("not_found")
    count = await db.scalar(
        select(func.count()).select_from(SavedAnswer).where(SavedAnswer.account_id == account_id)
    )
    if (count or 0) >= MOST_SAVED:
        raise Refused("too_many")
    practice, given = found
    question = practice.questions[given.number]
    source = source_of(practice_id, message_id)
    await db.execute(
        insert(SavedAnswer)
        .values(
            id=uuid4(),
            account_id=account_id,
            message_id=source,
            question_id=question["id"],
            question=question["text"],
            kind=question["kind"],
            skill=question["skill"],
            text=given.text,
        )
        .on_conflict_do_nothing(index_elements=[SavedAnswer.account_id, SavedAnswer.message_id])
    )
    mine = SavedAnswer.account_id == account_id, SavedAnswer.message_id == source
    return (await db.scalars(select(SavedAnswer).where(*mine))).one()


def source_of(practice_id: UUID, message_id: str) -> str:
    """The page names its messages, so only together with the practice is a name safe."""
    return f"{practice_id}/{message_id}"


async def sources(db: AsyncSession, account_id: UUID, among: Sequence[str]) -> set[str]:
    rows = await db.scalars(
        select(SavedAnswer.message_id).where(
            SavedAnswer.account_id == account_id, SavedAnswer.message_id.in_(among)
        )
    )
    return set(rows)


def matching(words: str) -> ColumnElement[bool]:
    """One person's saved answers are few, so looking inside them is quick enough."""
    return or_(
        *(where(SavedAnswer, **{f"{c}__icontains": words}) for c in ("question", "text", "note"))
    )


async def change(
    db: AsyncSession, account_id: UUID, saved_id: UUID, text: str, note: str
) -> SavedAnswer:
    row = await _mine(db, account_id, saved_id)
    row.text, row.note = text, note
    return row


async def remove(db: AsyncSession, account_id: UUID, saved_id: UUID) -> None:
    await db.delete(await _mine(db, account_id, saved_id))


async def remove_all(db: AsyncSession, account_id: UUID) -> None:
    await db.execute(delete(SavedAnswer).where(SavedAnswer.account_id == account_id))


async def everything(db: AsyncSession, account_id: UUID) -> list[SavedAnswer]:
    rows = await db.scalars(
        select(SavedAnswer)
        .where(SavedAnswer.account_id == account_id)
        .order_by(SavedAnswer.created_at)
        .limit(MOST_SAVED)
    )
    return list(rows)


async def _mine(db: AsyncSession, account_id: UUID, saved_id: UUID) -> SavedAnswer:
    row = await db.scalar(
        select(SavedAnswer)
        .where(SavedAnswer.id == saved_id, SavedAnswer.account_id == account_id)
        .with_for_update()
    )
    if row is None:
        raise Refused("not_found")
    return row
