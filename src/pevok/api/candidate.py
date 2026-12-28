"""What the candidate's page may ask for. The key travels in a header, never in the address.

The key says which interview. The session cookie says the right person is asking. The key is
needed every time, so another website cannot use the cookie alone.
"""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.accounts.accounts import SESSION, Accounts, Refused, Stage, state
from pevok.ai.chosen import ChosenAI
from pevok.api.logo import address
from pevok.api.sign_in import (
    Authenticator,
    BackupCodes,
    Code,
    NewAccount,
    SignIn,
    SignInCookie,
    refusal,
)
from pevok.core.config import Settings
from pevok.core.text import Storable
from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from pevok.events.changes import CANDIDATE
from pevok.interviews.access import agree, ask_for_person, ask_new_link, find_open_interview
from pevok.interviews.company import choices, logo_for
from pevok.interviews.conductor import Plan, Progress
from pevok.interviews.evidence import points
from pevok.interviews.hiring import record_of
from pevok.interviews.privacy import copy_for_candidate, delete_interview

bearer = HTTPBearer(auto_error=False)
Token = Annotated[str | None, Cookie(alias=SESSION)]


class Decision(BaseModel):
    forward: bool
    message: str


class Info(BaseModel):
    title: str
    company: str
    minutes: int
    questions: int
    checks: list[str]
    ai: list[str]
    """Who may receive the answers to word follow-ups. Empty when no AI does."""
    status: Literal["ready", "started", "finished"]
    agreed: bool
    extra_time: bool
    person_asked: bool
    email: str
    account: Stage
    signed_in: bool
    keep_days: int | None
    """Answers are deleted this long after the end. None means nobody set a day."""
    watch: bool
    """Whether a person at the company may watch."""
    logo: str | None
    """Where the company's logo is, when this interview is for that company."""
    decision: Decision | None
    """Only for the signed-in candidate. The link alone does not show it."""


def _as_list(ai: object) -> object:
    """A page opened before an upgrade knew one AI or none, and sends its name or null."""
    return [ai] if isinstance(ai, str) else ai or []


class Agreement(BaseModel):
    extra_time: bool = False
    ai: Annotated[
        list[Annotated[Storable, Field(max_length=300)]],
        Field(max_length=2),
        BeforeValidator(_as_list),
    ] = []
    """The AI companies the page named when they agreed. Answers go to no other."""


def candidate_routes(sessions: Sessions, settings: Settings, ai: ChosenAI) -> APIRouter:
    routes = APIRouter(prefix="/api/candidate")
    accounts = Accounts(sessions, settings.secret_key, "candidate")
    cookie = SignInCookie(SESSION, settings)

    async def interview_id(
        given: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> UUID:
        async with sessions() as db:
            found = await find_open_interview(db, given.credentials) if given else None
        if found is None:
            raise HTTPException(401, "This link does not work any more")
        return found

    Candidate = Annotated[UUID, Depends(interview_id)]

    async def info(candidate: UUID, token: str | None) -> Info:
        async with sessions() as db:
            row = await db.get_one(Interview, candidate)
            chosen = await choices(db, settings)
            plan = Plan.model_validate(row.plan)
            logo = await logo_for(db, plan.company, chosen)
            stage, signed_in = await state(db, "candidate", row.email, token)
        status = Progress.model_validate(row.progress).status
        decision = None
        if signed_in and stage == "ready" and row.forward is not None:
            decision = Decision(forward=row.forward, message=row.decision_message)
        return Info(
            title=plan.title,
            company=plan.company,
            minutes=round(plan.seconds / 60),
            questions=len(plan.questions),
            checks=[point for q in plan.questions for point in points(q.looking_for)],
            ai=ai.companies(chosen) if row.agreed_at is None else row.agreed_ai,
            status=status if status in ("ready", "finished") else "started",
            agreed=row.agreed_at is not None,
            extra_time=row.extra_time,
            person_asked=row.person_asked_at is not None,
            email=row.email,
            account=stage,
            signed_in=signed_in,
            decision=decision,
            keep_days=row.keep_days,
            watch=plan.watch,
            logo=address(logo),
        )

    @routes.get("")
    async def read(candidate: Candidate, token: Token = None) -> Info:
        return await info(candidate, token)

    @routes.post("/agree")
    async def accept(candidate: Candidate, agreement: Agreement, token: Token = None) -> Info:
        async with sessions.begin() as db:
            await agree(db, candidate, extra_time=agreement.extra_time, ai=agreement.ai)
        return await info(candidate, token)

    @routes.post("/new-link", status_code=204)
    async def new_link(
        given: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> None:
        """Always the same reply, so nobody can test whether a link was ever real."""
        if given:
            async with sessions.begin() as db:
                await ask_new_link(db, given.credentials)

    @routes.post("/person")
    async def person(candidate: Candidate, token: Token = None) -> Info:
        async with sessions.begin() as db:
            await ask_for_person(db, candidate)
        return await info(candidate, token)

    async def only_theirs(db: AsyncSession, candidate: UUID, token: str | None) -> Interview:
        row = await db.get_one(Interview, candidate)
        if await state(db, "candidate", row.email, token) != ("ready", True):
            raise refusal(Refused("sign_in_first"))
        return row

    @routes.post("/export")
    async def export(candidate: Candidate, token: Token = None) -> dict[str, Any]:
        async with sessions() as db:
            row = await only_theirs(db, candidate, token)
            if Progress.model_validate(row.progress).status != "finished":
                # The copy holds every question, so it would show them early.
                raise refusal(Refused("not_finished"))
            return copy_for_candidate(row, await record_of(db, candidate))

    @routes.post("/delete", status_code=204)
    async def delete(candidate: Candidate, token: Token = None) -> None:
        async with sessions.begin() as db:
            await only_theirs(db, candidate, token)
            await delete_interview(db, candidate, CANDIDATE)

    @routes.post("/account")
    async def create(candidate: Candidate, new: NewAccount, response: Response) -> Info:
        about = await info(candidate, None)
        if not about.agreed:
            raise refusal(Refused("agree_first"))
        try:
            token = await accounts.create(about.email, new.password)
        except Refused as refused:
            raise refusal(refused) from None
        cookie.set(response, token)
        return await info(candidate, token)

    @routes.post("/account/sign-in")
    async def sign_in(candidate: Candidate, given: SignIn, response: Response) -> Info:
        about = await info(candidate, None)
        try:
            token = await accounts.sign_in(
                about.email, given.password, given.code, given.backup_code
            )
        except Refused as refused:
            raise refusal(refused) from None
        cookie.set(response, token)
        return await info(candidate, token)

    @routes.post("/account/sign-out")
    async def sign_out(candidate: Candidate, response: Response, token: Token = None) -> Info:
        if token:
            await accounts.sign_out(token)
        cookie.remove(response)
        return await info(candidate, None)

    @routes.get("/account/authenticator")
    async def show_authenticator(candidate: Candidate, token: Token = None) -> Authenticator:
        about = await info(candidate, token)
        try:
            setup = await accounts.authenticator(about.email, token, about.company)
        except Refused as refused:
            raise refusal(refused) from None
        return Authenticator(key=setup.key, link=setup.link, picture=setup.picture)

    @routes.post("/account/authenticator")
    async def confirm(candidate: Candidate, given: Code, token: Token = None) -> BackupCodes:
        about = await info(candidate, token)
        try:
            codes = await accounts.confirm_authenticator(about.email, token, given.code)
        except Refused as refused:
            raise refusal(refused) from None
        return BackupCodes(codes=codes)

    @routes.post("/account/codes")
    async def new_codes(candidate: Candidate, token: Token = None) -> BackupCodes:
        about = await info(candidate, token)
        try:
            return BackupCodes(codes=await accounts.new_codes(about.email, token))
        except Refused as refused:
            raise refusal(refused) from None

    @routes.post("/account/codes/saved")
    async def codes_saved(candidate: Candidate, token: Token = None) -> Info:
        about = await info(candidate, token)
        try:
            await accounts.codes_saved(about.email, token)
        except Refused as refused:
            raise refusal(refused) from None
        return await info(candidate, token)

    return routes
