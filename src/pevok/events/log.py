"""The ordered record of an interview. The live connection only repeats what is in it."""

from collections.abc import Sequence
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.tables import Event, Interview

Audience = Literal["candidate", "employer"]
PAGE = 200


async def append(
    db: AsyncSession, interview_id: UUID, kind: str, data: dict[str, Any], audience: Audience
) -> int:
    """Adds an event in the caller's transaction and returns its number.

    Taking the number locks the interview until that transaction ends, so events
    become visible in order and a reader can never skip one.
    """
    seq: int | None = await db.scalar(
        update(Interview)
        .where(Interview.id == interview_id)
        .values(last_seq=Interview.last_seq + 1)
        .returning(Interview.last_seq)
    )
    if seq is None:
        raise LookupError(f"No interview {interview_id}")
    db.add(Event(interview_id=interview_id, seq=seq, kind=kind, data=data, audience=audience))
    await db.flush()
    return seq


async def read_after(
    db: AsyncSession, interview_id: UUID, after: int, reader: Audience
) -> Sequence[Event]:
    """The next events this reader may see. Candidates never get employer events."""
    query = select(Event).where(Event.interview_id == interview_id, Event.seq > after)
    if reader == "candidate":
        query = query.where(Event.audience == "candidate")
    return (await db.scalars(query.order_by(Event.seq).limit(PAGE))).all()
