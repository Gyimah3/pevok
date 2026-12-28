from datetime import timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.tables import Job


async def enqueue(
    db: AsyncSession,
    kind: str,
    data: dict[str, Any],
    unique_key: str,
    after: timedelta = timedelta(0),
) -> None:
    """Adds a job in the caller's transaction, so work and the reason for it are saved together.

    Asking twice with the same `unique_key` adds one job.
    It runs `after` this long at the earliest.
    """
    await db.execute(
        insert(Job)
        .values(
            id=uuid4(),
            kind=kind,
            unique_key=unique_key,
            data=data,
            status="queued",
            attempts=0,
            ready_at=func.clock_timestamp() + after,
        )
        .on_conflict_do_nothing(index_elements=["kind", "unique_key"])
    )
