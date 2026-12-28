"""Taking a copy of one interview, and deleting it for good."""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.db.engine import Sessions
from pevok.db.tables import Account, Event, Interview
from pevok.events.changes import PEVOK, note
from pevok.interviews.conductor import Plan
from pevok.interviews.report import conversation
from pevok.interviews.run import Refused

log = logging.getLogger(__name__)
AT_ONCE = 100


def delete_at(row: Interview) -> datetime | None:
    """When this interview goes away by itself. None when it does not."""
    if row.keep_days is None:
        return None
    return (row.finished_at or row.expires_at) + timedelta(days=row.keep_days)


def copy_for_candidate(row: Interview, events: Sequence[Event]) -> dict[str, Any]:
    plan = Plan.model_validate(row.plan)
    decision = None
    if row.forward is not None:
        decision = {"forward": row.forward, "message": row.decision_message}
    return {
        "made_at": datetime.now(UTC),
        "title": plan.title,
        "company": plan.company,
        "email": row.email,
        "invited_at": row.created_at,
        "agreed_to_ai_at": row.agreed_at,
        "extra_time": row.extra_time,
        "asked_for_a_person_at": row.person_asked_at,
        "finished_at": row.finished_at,
        "questions": [q.model_dump() for q in conversation(plan, events)],
        "decision": decision,
    }


def copy_for_employer(row: Interview, events: Sequence[Event]) -> dict[str, Any]:
    copy = copy_for_candidate(row, events)
    if copy["decision"]:
        copy["decision"] |= {"by": row.decided_by, "at": row.decided_at}
    record = [{"at": e.created_at, "kind": e.kind, "data": e.data} for e in events]
    return copy | {"name": row.name, "record": record}


async def delete_interview(db: AsyncSession, interview_id: UUID, by: str) -> None:
    """Removes the interview, every answer, and the account if nothing else needs it."""
    row = await db.get(Interview, interview_id, with_for_update=True)
    if row is None:
        raise Refused("not_found")
    note(db, by, "candidate_deleted", interview_id, row.plan.get("title", ""))
    email = row.email
    await db.execute(delete(Interview).where(Interview.id == interview_id))
    await db.execute(
        delete(Account).where(
            Account.side == "candidate",
            Account.email == email,
            ~exists().where(Interview.email == email),
        )
    )


async def delete_old(sessions: Sessions) -> int:
    """Deletes interviews that were kept as long as the candidate was told."""
    ends = func.coalesce(Interview.finished_at, Interview.expires_at)
    kept = func.make_interval(0, 0, 0, Interview.keep_days)
    old = (
        select(Interview.id)
        .where(Interview.keep_days.is_not(None), ends + kept <= func.now())
        .limit(AT_ONCE)
        .with_for_update(skip_locked=True)
    )
    gone = 0
    while True:
        async with sessions.begin() as db:
            ids = (await db.scalars(old)).all()
            for interview_id in ids:
                await delete_interview(db, interview_id, PEVOK)
        gone += len(ids)
        if len(ids) < AT_ONCE:
            break
    if gone:
        log.info("Deleted %s interviews that reached their last day", gone)
    return gone
