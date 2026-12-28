"""The numbers on the employer's first page. A fixed number of queries, however many interviews."""

from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from typing import Any, NamedTuple
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Float, Row, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from pevok.db.tables import Interview, Template

BUSIEST = 5
_FINISHED = Interview.finished_at.is_not(None)
_DECIDED = Interview.forward.is_not(None)
_READY = func.coalesce(Interview.progress["status"].astext, "ready") == "ready"


class Day(NamedTuple):
    day: date
    invited: int
    finished: int


async def per_day(db: AsyncSession, days: int, zone: ZoneInfo) -> list[Day]:
    """Every day in order, also the empty ones. A day is a day where the reader is."""
    last = datetime.now(zone).date()
    first = last - timedelta(days=days - 1)
    since = datetime.combine(first, time.min, zone)
    invited = await _by_day(db, Interview.created_at, since, zone)
    finished = await _by_day(db, Interview.finished_at, since, zone)
    every = (first + timedelta(days=n) for n in range(days))
    return [Day(day, invited.get(day, 0), finished.get(day, 0)) for day in every]


async def _by_day(
    db: AsyncSession, column: InstrumentedAttribute[Any], since: datetime, zone: ZoneInfo
) -> dict[date, int]:
    day: ColumnElement[date] = func.date(func.timezone(zone.key, column))
    rows = await db.execute(select(day, func.count()).where(column >= since).group_by(day))
    return {found: count for found, count in rows}


async def totals(db: AsyncSession) -> Row[int, int, int, int, int, int, Any]:
    used = cast(Interview.progress["used"].astext, Float)
    query = select(
        func.count().filter(_FINISHED).label("finished"),
        func.count().filter(~_FINISHED, ~_READY).label("answering"),
        func.count().filter(~_FINISHED, _READY).label("waiting"),
        func.count().filter(Interview.forward.is_(True)).label("forward"),
        func.count().filter(Interview.forward.is_(False)).label("not_now"),
        func.count().filter(_FINISHED, ~_DECIDED).label("review"),
        func.percentile_cont(0.5).within_group(used).filter(_FINISHED).label("usual_seconds"),
    ).select_from(Interview)
    return (await db.execute(query)).one()


async def busiest(db: AsyncSession) -> Sequence[Row[UUID, Any, int, int]]:
    """The interviews with the most people, for the bars."""
    people = func.count(Interview.id)
    query = (
        select(
            Template.id,
            Template.draft["title"].astext.label("title"),
            func.count().filter(_FINISHED).label("finished"),
            people.label("invited"),
        )
        .join(Interview, Interview.template_id == Template.id)
        .group_by(Template.id)
        .order_by(people.desc(), Template.id)
        .limit(BUSIEST)
    )
    return (await db.execute(query)).all()
