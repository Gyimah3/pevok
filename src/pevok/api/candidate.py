"""What the candidate's page may ask for. The key travels in a header, never in the address.

The key says which interview. The session cookie says the right person is asking. The key is
needed every time, so another website cannot use the cookie alone.
"""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from pevok.accounts.accounts import SESSION, SIGNED_IN_FOR, Accounts, Refused, Stage, state
from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from pevok.interviews.access import agree, ask_for_person, find_open_interview
from pevok.interviews.conductor import Plan, Progress

STATUS = {"wrong_sign_in": 403, "wrong_code": 403, "sign_in_first": 403, "locked": 429}
"""Every other refusal is a 409: right person, wrong moment."""

bearer = HTTPBearer(auto_error=False)
Token = Annotated[str | None, Cookie(alias=SESSION)]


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
    email: str
    account: Stage
    signed_in: bool


class Agreement(BaseModel):
    extra_time: bool = False


class NewAccount(BaseModel):
    password: str = Field(max_length=1000, repr=False)


class SignIn(NewAccount):
    code: str = Field(default="", max_length=20, repr=False)
    backup_code: str = Field(default="", max_length=40, repr=False)


class Code(BaseModel):
    code: str = Field(max_length=20, repr=False)


class Authenticator(BaseModel):
    key: str
    link: str
    picture: str


class BackupCodes(BaseModel):
    codes: list[str]


def refusal(refused: Refused) -> HTTPException:
    headers = {"Retry-After": str(refused.wait)} if refused.wait else None
    return HTTPException(STATUS.get(refused.code, 409), refused.code, headers)


def candidate_routes(sessions: Sessions, settings: Settings) -> APIRouter:
    routes = APIRouter(prefix="/api/candidate")
    accounts = Accounts(sessions, settings.secret_key)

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
            stage, signed_in = await state(db, row.email, token)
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
            email=row.email,
            account=stage,
            signed_in=signed_in,
        )

    def remember(response: Response, token: str) -> None:
        response.set_cookie(
            SESSION,
            token,
            max_age=int(SIGNED_IN_FOR.total_seconds()),
            httponly=True,
            samesite="strict",
            secure=settings.public_url.startswith("https://"),
        )

    @routes.get("")
    async def read(candidate: Candidate, token: Token = None) -> Info:
        return await info(candidate, token)

    @routes.post("/agree")
    async def accept(candidate: Candidate, agreement: Agreement, token: Token = None) -> Info:
        async with sessions.begin() as db:
            await agree(db, candidate, extra_time=agreement.extra_time)
        return await info(candidate, token)

    @routes.post("/person")
    async def person(candidate: Candidate, token: Token = None) -> Info:
        async with sessions.begin() as db:
            await ask_for_person(db, candidate)
        return await info(candidate, token)

    @routes.post("/account")
    async def create(candidate: Candidate, new: NewAccount, response: Response) -> Info:
        about = await info(candidate, None)
        if not about.agreed:
            raise refusal(Refused("agree_first"))
        try:
            token = await accounts.create(about.email, new.password)
        except Refused as refused:
            raise refusal(refused) from None
        remember(response, token)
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
        remember(response, token)
        return await info(candidate, token)

    @routes.post("/account/sign-out")
    async def sign_out(candidate: Candidate, response: Response, token: Token = None) -> Info:
        if token:
            await accounts.sign_out(token)
        response.delete_cookie(SESSION, httponly=True, samesite="strict")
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
