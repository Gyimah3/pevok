"""Who may enter an interview."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.keys import fingerprint, new_key
from pevok.db.tables import Interview
from pevok.interviews.conductor import Plan


async def new_interview(db: AsyncSession, plan: Plan, open_for: timedelta) -> tuple[UUID, str]:
    """Returns the interview and its key. The key cannot be read again later."""
    key = new_key()
    interview = Interview(
        id=uuid4(),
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
