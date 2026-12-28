"""The questions an employer prepares before inviting anyone."""

from typing import Annotated, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.text import Storable
from pevok.db.query import Query
from pevok.db.tables import Interview, Template
from pevok.interviews.conductor import Plan, PlanQuestion
from pevok.interviews.run import Refused

Short = Annotated[Storable, Field(max_length=200)]
Long = Annotated[Storable, Field(max_length=2_000)]


class DraftQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[Storable, Field(min_length=1, max_length=100)]
    text: Long = ""
    looking_for: Long = ""
    follow_up_about: Long = ""
    seconds: int = Field(default=180, ge=30, le=3600)
    required: bool = True


class Draft(BaseModel):
    """Like a `Plan`, but it may be saved half written."""

    model_config = ConfigDict(extra="forbid")

    title: Short = ""
    company: Short = ""
    minutes: int = Field(default=30, ge=5, le=240)
    follow_ups: int = Field(default=1, ge=0, le=3)
    """The most follow-ups for each question."""
    questions: list[DraftQuestion] = Field(default=[], max_length=50)

    @model_validator(mode="after")
    def _ids_differ(self) -> Self:
        if len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("Every question needs its own id")
        return self


def missing(draft: Draft) -> list[str]:
    """What must be done before anyone can be invited, in the order of the page."""
    gaps = [name for name in ("title", "company") if not getattr(draft, name).strip()]
    if not draft.questions:
        gaps.append("no_questions")
    for number, q in enumerate(draft.questions, start=1):
        if not q.text.strip() or not q.looking_for.strip():
            gaps.append(f"question_{number}")
    if sum(q.seconds for q in draft.questions if q.required) > draft.minutes * 60:
        gaps.append("too_long")
    return gaps


def plan_of(draft: Draft) -> Plan:
    if missing(draft):
        raise Refused("not_finished")
    return Plan(
        title=draft.title.strip(),
        company=draft.company.strip(),
        seconds=draft.minutes * 60,
        questions=[
            PlanQuestion(**q.model_dump(), max_follow_ups=draft.follow_ups) for q in draft.questions
        ],
    )


async def new_template(db: AsyncSession) -> Template:
    latest = await Query(Template).order_by("-created_at").first(db)
    company = latest.draft["company"] if latest else ""
    row = Template(id=uuid4(), draft=Draft(company=company).model_dump(), version=1)
    db.add(row)
    await db.flush()
    return row


async def find_template(db: AsyncSession, template_id: UUID, *, lock: bool = False) -> Template:
    row = await db.get(Template, template_id, with_for_update=lock)
    if row is None:
        raise Refused("not_found")
    return row


async def save_template(
    db: AsyncSession, template_id: UUID, version: int, draft: Draft
) -> Template:
    row = await find_template(db, template_id, lock=True)
    if row.version != version:
        raise Refused("changed_elsewhere")
    row.draft, row.version = draft.model_dump(), version + 1
    return row


async def is_used(db: AsyncSession, template_id: UUID) -> bool:
    used = select(exists().where(Interview.template_id == template_id))
    return (await db.execute(used)).scalar_one()


async def delete_template(db: AsyncSession, template_id: UUID) -> None:
    # The lock makes an invitation wait, so it cannot slip in between the two steps.
    row = await find_template(db, template_id, lock=True)
    if await is_used(db, template_id):
        raise Refused("already_used")
    await db.delete(row)
