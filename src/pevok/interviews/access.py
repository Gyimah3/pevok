"""Who may enter an interview."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.email import clean_email
from pevok.core.keys import fingerprint, new_key
from pevok.db.tables import Interview
from pevok.events.log import append
from pevok.interviews.conductor import Plan, Progress


async def new_interview(
    db: AsyncSession,
    plan: Plan,
    open_for: timedelta,
    email: str,
    name: str = "",
    template_id: UUID | None = None,
    keep_days: int | None = None,
) -> tuple[UUID, str]:
    """Returns the interview and its key. The key cannot be read again later."""
    key = new_key()
    interview = Interview(
        id=uuid4(),
        email=clean_email(email),
        name=name,
        template_id=template_id,
        keep_days=keep_days,
        key_fingerprint=fingerprint(key),
        plan=plan.model_dump(mode="json"),
        expires_at=datetime.now(UTC) + open_for,
    )
    db.add(interview)
    await db.flush()
    return interview.id, key


async def find_open_interview(db: AsyncSession, key: str) -> UUID | None:
    return await db.scalar(
        select(Interview.id).where(
            Interview.key_fingerprint == fingerprint(key),
            Interview.expires_at > datetime.now(UTC),
        )
    )


async def ask_new_link(db: AsyncSession, key: str) -> None:
    """Only for a link that has ended. A wrong key changes nothing and says nothing."""
    now = datetime.now(UTC)
    await db.execute(
        update(Interview)
        .where(Interview.key_fingerprint == fingerprint(key), Interview.expires_at <= now)
        .values(link_asked_at=now)
    )


async def agree(
    db: AsyncSession, interview_id: UUID, *, extra_time: bool = False, ai: Sequence[str] = ()
) -> None:
    """Records that the candidate agrees to an AI interview. Only possible before it starts."""
    row = await db.get_one(Interview, interview_id, with_for_update=True)
    if Progress.model_validate(row.progress).status != "ready":
        return
    if row.agreed_at is None:
        await append(db, interview_id, "agreed", {"extra_time": extra_time}, "employer")
        row.agreed_at = datetime.now(UTC)
        row.agreed_ai = list(ai)
    row.extra_time = extra_time


async def ask_for_person(db: AsyncSession, interview_id: UUID) -> None:
    row = await db.get_one(Interview, interview_id, with_for_update=True)
    if row.person_asked_at is None:
        await append(db, interview_id, "person_asked", {}, "employer")
        row.person_asked_at = datetime.now(UTC)
