"""What an employer does with candidates: invite, give a new link, and decide."""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.keys import fingerprint, new_key
from pevok.db.query import Query
from pevok.db.tables import Event, Interview
from pevok.events.log import append
from pevok.interviews.access import new_interview
from pevok.interviews.run import Refused
from pevok.interviews.templates import Draft, find_template, plan_of

DECISION_OPEN_FOR = timedelta(days=30)
"""How long the candidate can read the decision on their link."""
MOST_EVENTS = 2_000

Stage = Literal["invited", "started", "review", "decided"]
Show = Literal["all", "invited", "review", "decided"]
SHOW: dict[Show, dict[str, bool]] = {
    "all": {},
    "invited": {"finished_at__isnull": True},
    "review": {"finished_at__isnull": False, "forward__isnull": True},
    "decided": {"forward__isnull": False},
}
_FINISHED = Interview.finished_at.is_not(None)
_DECIDED = Interview.forward.is_not(None)


def stage_of(row: Interview) -> Stage:
    if row.forward is not None:
        return "decided"
    if row.finished_at is not None:
        return "review"
    return "invited" if row.progress.get("status", "ready") == "ready" else "started"


async def invite(
    db: AsyncSession, template_id: UUID, name: str, email: str, open_for: timedelta
) -> tuple[UUID, str]:
    """Returns the interview and the key of its link."""
    row = await find_template(db, template_id, lock=True)
    plan = plan_of(Draft.model_validate(row.draft))
    return await new_interview(db, plan, open_for, email, name, template_id)


async def new_link(db: AsyncSession, interview_id: UUID, open_for: timedelta) -> str:
    """Returns a new key. The old link stops working at once."""
    row = await _lock(db, interview_id)
    key = new_key()
    row.key_fingerprint = fingerprint(key)
    row.expires_at = datetime.now(UTC) + open_for
    row.link_asked_at = None
    await append(db, interview_id, "new_link", {}, "employer")
    return key


async def end_link(db: AsyncSession, interview_id: UUID) -> None:
    row = await _lock(db, interview_id)
    if stage_of(row) != "invited":
        raise Refused("already_started")
    row.expires_at = datetime.now(UTC)
    await append(db, interview_id, "link_ended", {}, "employer")


async def person_arranged(db: AsyncSession, interview_id: UUID) -> None:
    row = await _lock(db, interview_id)
    if row.person_asked_at and not row.person_arranged_at:
        row.person_arranged_at = datetime.now(UTC)
        await append(db, interview_id, "person_arranged", {}, "employer")


async def decide(
    db: AsyncSession, interview_id: UUID, forward: bool, message: str, by: str
) -> None:
    """Deciding again replaces what the candidate sees. The record keeps both."""
    row = await _lock(db, interview_id)
    if row.finished_at is None:
        raise Refused("not_finished")
    now = datetime.now(UTC)
    row.forward, row.decision_message = forward, message
    row.decided_at, row.decided_by = now, by
    row.expires_at = max(row.expires_at, now + DECISION_OPEN_FOR)
    data = {"forward": forward, "message": message, "by": by}
    await append(db, interview_id, "decided", data, "employer")


async def find_interview(db: AsyncSession, interview_id: UUID) -> Interview:
    row = await db.get(Interview, interview_id)
    if row is None:
        raise Refused("not_found")
    return row


async def record_of(db: AsyncSession, interview_id: UUID) -> list[Event]:
    query = Query(Event).filter(interview_id=interview_id).order_by("seq")
    return list(await query.list(db, limit=MOST_EVENTS))


async def counts(db: AsyncSession) -> dict[Show, int]:
    query = select(
        func.count(),
        func.count().filter(_FINISHED, ~_DECIDED),
        func.count().filter(_DECIDED),
    ).select_from(Interview)
    everyone, review, decided = (await db.execute(query)).one()
    return {
        "all": everyone,
        "invited": everyone - review - decided,
        "review": review,
        "decided": decided,
    }


async def counts_by_template(
    db: AsyncSession, template_ids: list[UUID]
) -> Mapping[Any, dict[str, int]]:
    query = (
        select(
            Interview.template_id,
            func.count().filter(~_FINISHED),
            func.count().filter(_FINISHED, ~_DECIDED),
            func.count().filter(_FINISHED),
        )
        .where(Interview.template_id.in_(template_ids))
        .group_by(Interview.template_id)
    )
    rows = (await db.execute(query)).all()
    return {
        template_id: {"invited": invited, "review": review, "done": done}
        for template_id, invited, review, done in rows
    }


async def waiting_requests(db: AsyncSession, *, limit: int) -> list[Interview]:
    """Candidates who asked for a person or a new link and have no answer yet."""
    wants_person = and_(
        Interview.person_asked_at.is_not(None), Interview.person_arranged_at.is_(None)
    )
    query = Query(Interview).filter(or_(wants_person, Interview.link_asked_at.is_not(None)))
    return list(await query.order_by("created_at").list(db, limit=limit))


async def _lock(db: AsyncSession, interview_id: UUID) -> Interview:
    row = await db.get(Interview, interview_id, with_for_update=True)
    if row is None:
        raise Refused("not_found")
    return row
