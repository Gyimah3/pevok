"""The questions an employer prepares before inviting anyone."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import ColumnElement, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.text import Storable
from pevok.db.query import Query
from pevok.db.tables import Change, Interview, Template
from pevok.events.changes import note
from pevok.interviews.conductor import MOST_IMPORTANT, Important, Plan, PlanQuestion
from pevok.interviews.evidence import points
from pevok.interviews.important import chosen
from pevok.interviews.planning import Preparation, opening_seconds, require_brief, review
from pevok.interviews.question_checks import private, unfair
from pevok.interviews.run import Refused

ONE_SITTING = timedelta(minutes=30)
Short = Annotated[Storable, Field(max_length=200)]
Long = Annotated[Storable, Field(max_length=2_000)]


Show = Literal["all", "open", "draft"]
USED = exists().where(Interview.template_id == Template.id)
"""Someone was invited with it."""


def matching(find: str, show: Show) -> list[ColumnElement[bool]]:
    """Titles that contain these words. One company has few enough interviews to look through."""
    title = Template.draft["title"].astext
    wanted: list[ColumnElement[bool]] = []
    if find.strip():
        wanted.append(title.icontains(find.strip(), autoescape=True))
    if show != "all":
        wanted.append(USED if show == "open" else ~USED)
    return wanted


class DraftQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[Storable, Field(min_length=1, max_length=100)]
    text: Long = ""
    looking_for: Long = ""
    follow_up_about: Long = ""
    deeper: dict[Long, Annotated[Storable, Field(max_length=400)]] = Field(
        default={}, max_length=20
    )
    """A follow-up kept ready for a point, by its exact words."""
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
    level: int = Field(default=1, ge=0, le=2)
    """Years of experience: 0 to 1, 2 to 4, or 5 and more."""
    watch: bool = True
    """Whether colleagues may watch while it goes on."""
    preparation: Preparation | None = None
    questions: list[DraftQuestion] = Field(default=[], max_length=50)
    important: list[Important] | None = Field(default=None, max_length=MOST_IMPORTANT)
    """What the report shows first. None until someone changes what we suggest."""

    @model_validator(mode="after")
    def _ids_differ(self) -> Self:
        if len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("Every question needs its own id")
        return self


def missing(draft: Draft) -> list[str]:
    """What must be done before anyone can be invited, in the order of the page."""
    gaps = [name for name in ("title", "company") if not getattr(draft, name).strip()]
    if draft.preparation and draft.preparation.areas:
        gaps.append("review_plan")
    elif not draft.questions:
        gaps.append("no_questions")
    for number, q in enumerate(draft.questions, start=1):
        if not q.text.strip() or not q.looking_for.strip():
            gaps.append(f"question_{number}")
        ready = [q.deeper[point] for point in points(q.looking_for) if point in q.deeper]
        if any(unfair(words) or private(words) for words in ready):
            gaps.append(f"follow_up_{number}")
    if sum(q.seconds for q in draft.questions if q.required) > draft.minutes * 60:
        gaps.append("too_long")
    return gaps


def approved(draft: Draft) -> Draft:
    brief = require_brief(draft.title, draft.preparation)
    if draft.questions:
        raise Refused("changed_elsewhere")
    review(brief, draft.level)
    if brief.mode == "run" and not draft.follow_ups:
        raise Refused("need_follow_ups")
    seconds = opening_seconds(draft.minutes, len(brief.areas), draft.follow_ups)
    questions = [
        DraftQuestion(
            id=str(uuid4()),
            text=a.question.strip(),
            looking_for="\n".join(points(a.evidence)),
            seconds=seconds,
        )
        for a in brief.areas
    ]
    return draft.model_copy(
        update={"questions": questions, "preparation": brief.model_copy(update={"areas": []})}
    )


def plan_of(draft: Draft) -> Plan:
    if missing(draft):
        raise Refused("not_finished")
    return Plan(
        title=draft.title.strip(),
        company=draft.company.strip(),
        seconds=draft.minutes * 60,
        watch=draft.watch,
        important=chosen(draft.important, draft.questions),
        questions=[
            PlanQuestion(**q.model_dump(), max_follow_ups=draft.follow_ups) for q in draft.questions
        ],
    )


async def new_template(db: AsyncSession, by: str, start: Draft) -> Template:
    """`start` has the company's usual values."""
    latest = await Query(Template).order_by("-created_at").first(db)
    company = start.company or (latest.draft["company"] if latest else "")
    draft = start.model_copy(update={"company": company})
    row = Template(id=uuid4(), draft=draft.model_dump(), version=1)
    db.add(row)
    note(db, by, "interview_made", row.id)
    await db.flush()
    return row


async def find_template(db: AsyncSession, template_id: UUID, *, lock: bool = False) -> Template:
    row = await db.get(Template, template_id, with_for_update=lock)
    if row is None:
        raise Refused("not_found")
    return row


async def save_template(
    db: AsyncSession, template_id: UUID, version: int, draft: Draft, by: str
) -> Template:
    row = await find_template(db, template_id, lock=True)
    if row.version != version:
        raise Refused("changed_elsewhere")
    row.draft, row.version = draft.model_dump(), version + 1
    # Words are saved while typing, so one sitting is one line in the log.
    latest = await Query(Change).filter(subject_id=template_id).order_by("-id").first(db)
    lately = datetime.now(UTC) - ONE_SITTING
    if not (
        latest and latest.action == "questions_changed" and latest.by == by and latest.at > lately
    ):
        note(db, by, "questions_changed", template_id)
    return row


async def is_used(db: AsyncSession, template_id: UUID) -> bool:
    used = select(exists().where(Interview.template_id == template_id))
    return (await db.execute(used)).scalar_one()


async def delete_template(db: AsyncSession, template_id: UUID, by: str) -> None:
    # The lock makes an invitation wait, so it cannot slip in between the two steps.
    row = await find_template(db, template_id, lock=True)
    if await is_used(db, template_id):
        raise Refused("already_used")
    note(db, by, "interview_deleted", template_id, row.draft["title"])
    await db.delete(row)
