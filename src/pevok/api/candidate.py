"""What the candidate's page may ask for. The key travels in a header, never in the address."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from pevok.interviews.access import agree, ask_for_person, find_open_interview
from pevok.interviews.conductor import Plan, Progress

bearer = HTTPBearer(auto_error=False)


class Info(BaseModel):
    title: str
    company: str
    minutes: int
    questions: int
    checks: list[str]
    ai: str | None
    """Who receives the answers to word follow-ups. None when no AI does."""
    status: Literal["ready", "started", "finished"]
    agreed: bool
    extra_time: bool
    person_asked: bool


class Agreement(BaseModel):
    extra_time: bool = False


def candidate_routes(sessions: Sessions, settings: Settings) -> APIRouter:
    routes = APIRouter(prefix="/api/candidate")

    async def interview_id(
        given: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> UUID:
        async with sessions() as db:
            found = await find_open_interview(db, given.credentials) if given else None
        if found is None:
            raise HTTPException(401, "This link does not work any more")
        return found

    Candidate = Annotated[UUID, Depends(interview_id)]

    async def info(candidate: UUID) -> Info:
        async with sessions() as db:
            row = await db.get_one(Interview, candidate)
        plan, status = Plan.model_validate(row.plan), Progress.model_validate(row.progress).status
        return Info(
            title=plan.title,
            company=plan.company,
            minutes=round(plan.seconds / 60),
            questions=len(plan.questions),
            checks=[q.looking_for for q in plan.questions],
            ai=settings.model.partition(":")[0] if settings.model else None,
            status=status if status in ("ready", "finished") else "started",
            agreed=row.agreed_at is not None,
            extra_time=row.extra_time,
            person_asked=row.person_asked_at is not None,
        )

    @routes.get("")
    async def read(candidate: Candidate) -> Info:
        return await info(candidate)

    @routes.post("/agree")
    async def accept(candidate: Candidate, agreement: Agreement) -> Info:
        async with sessions.begin() as db:
            await agree(db, candidate, extra_time=agreement.extra_time)
        return await info(candidate)

    @routes.post("/person")
    async def person(candidate: Candidate) -> Info:
        async with sessions.begin() as db:
            await ask_for_person(db, candidate)
        return await info(candidate)

    return routes
