"""What the employer's pages may ask for.

Every request needs the X-Pevok header. Browsers do not let another website send it, so the
session cookie cannot be used from there. Everything about candidates needs a full sign-in.
"""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from fastapi import Query as Query_
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.accounts import accounts as people
from pevok.accounts.accounts import EMPLOYER_SESSION, Accounts
from pevok.api.ai import Provider, can_use, providers
from pevok.api.logo import address, sent_picture
from pevok.api.sign_in import (
    Authenticator,
    BackupCodes,
    Code,
    NewAccount,
    NewPassword,
    SignIn,
    SignInCookie,
    device_name,
    refusal,
)
from pevok.core.config import Settings
from pevok.core.email import clean_email
from pevok.core.text import Storable
from pevok.db.engine import Sessions
from pevok.db.query import BadQuery, Page, Query
from pevok.db.tables import Base, Change, Interview, Template
from pevok.events.changes import note
from pevok.interviews import dashboard as numbers
from pevok.interviews import hiring, privacy, templates
from pevok.interviews.company import Choices, choices, choose, logo, set_logo
from pevok.interviews.conductor import Plan, Progress
from pevok.interviews.report import QuestionReport, conversation
from pevok.interviews.run import Refused

PAGE = 50
MOST_REQUESTS = 50

bearer = HTTPBearer(auto_error=False)
Given = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
Token = Annotated[str | None, Cookie(alias=EMPLOYER_SESSION)]
Days = Annotated[int, Field(ge=1, le=30)]
Agent = Annotated[str | None, Header(alias="User-Agent")]


class Me(BaseModel):
    email: str | None
    """Who is signed in, or whose setup link this is."""
    name: str = ""
    account: people.Stage
    signed_in: bool
    ai: str | None
    """The AI that writes follow-ups. None when there is none."""
    company: str = ""
    logo: str | None = None


class NewName(BaseModel):
    name: Annotated[Storable, Field(max_length=100)]


class DeviceView(BaseModel):
    device: str
    since: datetime
    here: bool


class Security(BaseModel):
    codes_left: int
    devices: list[DeviceView]


class CompanyView(Choices):
    providers: list[Provider]
    logo: str | None


class DayView(BaseModel):
    day: date
    invited: int
    finished: int


class PeopleNow(BaseModel):
    finished: int
    answering: int
    waiting: int


class Decisions(BaseModel):
    forward: int
    not_now: int
    review: int


class Busy(BaseModel):
    id: UUID
    title: str
    finished: int
    invited: int


class DashboardView(BaseModel):
    days: list[DayView]
    people: PeopleNow
    decisions: Decisions
    usual_minutes: int | None
    open_interviews: int
    interviews: list[Busy]


class EmployerSignIn(SignIn):
    email: Storable = Field(max_length=300)


class TemplateView(BaseModel):
    id: UUID
    version: int
    draft: templates.Draft
    missing: list[str]
    used: bool


class TemplateRow(BaseModel):
    id: UUID
    title: str
    questions: int
    minutes: int
    level: int
    made_at: datetime
    invited: int = 0
    review: int = 0
    done: int = 0


class TemplatePage(BaseModel):
    rows: list[TemplateRow]
    next: str | None


class SaveTemplate(BaseModel):
    version: int
    draft: templates.Draft


class Invitation(BaseModel):
    name: Annotated[Storable, Field(min_length=1, max_length=200)]
    email: Annotated[Storable, AfterValidator(clean_email)]
    days: Days = 7


class Invited(BaseModel):
    id: UUID
    link: str


class NewLink(BaseModel):
    days: Days = 7


class Link(BaseModel):
    link: str


class InterviewRow(BaseModel):
    id: UUID
    title: str
    name: str
    email: str
    state: hiring.Stage
    forward: bool | None
    link_ended: bool
    invited_at: datetime
    finished_at: datetime | None


class InterviewPage(BaseModel):
    rows: list[InterviewRow]
    next: str | None


class CandidateRequest(BaseModel):
    id: UUID
    name: str
    email: str
    title: str
    wants: Literal["person", "link"]


class Overview(BaseModel):
    counts: dict[hiring.Show, int]
    requests: list[CandidateRequest]


class NewDecision(BaseModel):
    forward: bool
    message: Annotated[Storable, Field(max_length=2_000)]


class Decision(NewDecision):
    by: str
    at: datetime


class Report(InterviewRow):
    minutes: int
    extra_time: bool
    ended_early: bool
    questions: list[QuestionReport]
    decision: Decision | None
    delete_at: datetime | None
    """When it goes away by itself, if it does."""


class ChangeRow(BaseModel):
    at: datetime
    by: str
    action: str
    about: str
    name: str | None
    interview_id: UUID | None
    """Only while the candidate still exists."""


class ChangePage(BaseModel):
    rows: list[ChangeRow]
    next: str | None


def employer_routes(sessions: Sessions, settings: Settings) -> APIRouter:
    accounts = Accounts(sessions, settings.secret_key, "employer")
    cookie = SignInCookie(EMPLOYER_SESSION, settings)

    async def our_page(x_pevok: Annotated[str | None, Header()] = None) -> None:
        if x_pevok is None:
            raise HTTPException(403, "wrong_page")

    routes = APIRouter(prefix="/api/employer", dependencies=[Depends(our_page)])

    async def signed_in(token: Token = None) -> str:
        async with sessions() as db:
            found = await people.signed_in_as(db, "employer", token)
        if found is None or found[1] != "ready":
            raise refusal(people.Refused("sign_in_first"))
        return found[0]

    Employer = Annotated[str, Depends(signed_in)]

    @contextmanager
    def account_step() -> Iterator[None]:
        try:
            yield
        except people.Refused as refused:
            raise refusal(refused) from None

    @asynccontextmanager
    async def database() -> AsyncIterator[AsyncSession]:
        try:
            async with sessions.begin() as db:
                yield db
        except Refused as refused:
            status = 404 if refused.code == "not_found" else 409
            raise HTTPException(status, refused.code) from None

    # Signing in

    async def me(token: str | None) -> Me:
        async with sessions() as db:
            found = await people.signed_in_as(db, "employer", token)
            if found is None:
                return Me(email=None, account="none", signed_in=False, ai=None)
            name = await people.name_of(db, "employer", found[0])
            chosen, picture = await choices(db, settings), await logo(db)
        return Me(
            email=found[0],
            name=name,
            account=found[1],
            signed_in=True,
            ai=chosen.ai,
            company=chosen.company,
            logo=address(picture),
        )

    async def email_of(token: str | None) -> str:
        async with sessions() as db:
            found = await people.signed_in_as(db, "employer", token)
        if found is None:
            raise refusal(people.Refused("sign_in_first"))
        return found[0]

    @routes.get("")
    async def read(given: Given, token: Token = None) -> Me:
        if given is None:
            return await me(token)
        async with sessions() as db:
            email = await people.invited_employer(db, given.credentials)
        return Me(email=email, account="none", signed_in=False, ai=None)

    @routes.post("/account")
    async def create(given: Given, new: NewAccount, response: Response, agent: Agent = None) -> Me:
        async with sessions() as db:
            email = await people.invited_employer(db, given.credentials) if given else None
        if email is None:
            raise HTTPException(401, "link_ended")
        with account_step():
            token = await accounts.create(email, new.password, device_name(agent))
        cookie.set(response, token)
        return await me(token)

    @routes.post("/account/sign-in")
    async def sign_in(given: EmployerSignIn, response: Response, agent: Agent = None) -> Me:
        with account_step():
            token = await accounts.sign_in(
                given.email.strip().lower(),
                given.password,
                given.code,
                given.backup_code,
                device_name(agent),
            )
        cookie.set(response, token)
        return await me(token)

    @routes.post("/account/sign-out")
    async def sign_out(response: Response, token: Token = None) -> Me:
        if token:
            await accounts.sign_out(token)
        cookie.remove(response)
        return await me(None)

    @routes.get("/account/authenticator")
    async def show_authenticator(token: Token = None) -> Authenticator:
        email = await email_of(token)
        with account_step():
            setup = await accounts.authenticator(email, token, "Pevok")
        return Authenticator(key=setup.key, link=setup.link, picture=setup.picture)

    @routes.post("/account/authenticator")
    async def confirm(given: Code, token: Token = None) -> BackupCodes:
        email = await email_of(token)
        with account_step():
            codes = await accounts.confirm_authenticator(email, token, given.code)
        return BackupCodes(codes=codes)

    @routes.post("/account/codes")
    async def new_codes(token: Token = None) -> BackupCodes:
        email = await email_of(token)
        with account_step():
            return BackupCodes(codes=await accounts.new_codes(email, token))

    @routes.post("/account/codes/saved")
    async def codes_saved(token: Token = None) -> Me:
        email = await email_of(token)
        with account_step():
            await accounts.codes_saved(email, token)
        return await me(token)

    # Changing a finished account

    def proof(given: SignIn) -> people.Proof:
        return people.Proof(given.password, given.code, given.backup_code)

    @routes.put("/account/name")
    async def rename(by: Employer, given: NewName, token: Token = None) -> Me:
        async with sessions.begin() as db:
            await people.rename(db, "employer", by, given.name.strip())
        return await me(token)

    @routes.get("/account/security")
    async def security(by: Employer, token: Token = None) -> Security:
        async with sessions() as db:
            left = await people.codes_left(db, "employer", by)
            found = await people.devices(db, "employer", by, token or "")
        rows = [DeviceView(device=d.device, since=d.since, here=d.here) for d in found]
        return Security(codes_left=left, devices=rows)

    @routes.post("/account/password")
    async def change_password(by: Employer, given: NewPassword, token: Token = None) -> None:
        with account_step():
            await accounts.change_password(by, token, proof(given), given.new_password)

    @routes.post("/account/codes/new")
    async def replace_codes(by: Employer, given: SignIn, token: Token = None) -> BackupCodes:
        with account_step():
            return BackupCodes(codes=await accounts.replace_codes(by, token, proof(given)))

    @routes.post("/account/phone")
    async def new_phone(by: Employer, given: SignIn, token: Token = None) -> Authenticator:
        with account_step():
            setup = await accounts.new_phone(by, token, proof(given), "Pevok")
        return Authenticator(key=setup.key, link=setup.link, picture=setup.picture)

    @routes.post("/account/phone/confirm")
    async def confirm_phone(by: Employer, given: Code, token: Token = None) -> BackupCodes:
        with account_step():
            return BackupCodes(codes=await accounts.confirm_phone(by, token, given.code))

    @routes.post("/account/sign-out-others")
    async def sign_out_others(by: Employer, token: Token = None) -> None:
        with account_step():
            await accounts.sign_out_others(by, token)

    # What the company chose

    @routes.get("/settings")
    async def read_settings(_: Employer) -> CompanyView:
        async with sessions() as db:
            now, picture = await choices(db, settings), await logo(db)
        return CompanyView(**now.model_dump(), providers=providers(), logo=address(picture))

    @routes.put("/settings")
    async def save_settings(by: Employer, given: Choices) -> CompanyView:
        if given.model and not can_use(given.model):
            raise HTTPException(409, "no_ai_key")
        async with sessions.begin() as db:
            await choose(db, given, by)
        return await read_settings(by)

    @routes.put("/logo")
    async def new_logo(by: Employer, request: Request) -> CompanyView:
        picture = await sent_picture(request)
        async with sessions.begin() as db:
            await set_logo(db, picture, by)
        return await read_settings(by)

    @routes.delete("/logo")
    async def no_logo(by: Employer) -> CompanyView:
        async with sessions.begin() as db:
            await set_logo(db, None, by)
        return await read_settings(by)

    @routes.get("/dashboard")
    async def dashboard(
        _: Employer,
        days: Annotated[int, Query_(ge=1, le=91)] = 30,
        zone: str = "UTC",
    ) -> DashboardView:
        try:
            where = ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise HTTPException(422, "bad_request") from None
        async with sessions() as db:
            per_day = await numbers.per_day(db, days, where)
            total = await numbers.totals(db)
            busy = await numbers.busiest(db)
            used = await Query(Template).filter(templates.USED).count(db)
        usual = total.usual_seconds
        return DashboardView(
            days=[DayView(**d._asdict()) for d in per_day],
            people=PeopleNow(
                finished=total.finished, answering=total.answering, waiting=total.waiting
            ),
            decisions=Decisions(forward=total.forward, not_now=total.not_now, review=total.review),
            usual_minutes=None if usual is None else max(1, round(usual / 60)),
            open_interviews=used,
            interviews=[Busy(**row._asdict()) for row in busy],
        )

    # Preparing questions

    async def shown(db: AsyncSession, row: Template) -> TemplateView:
        draft = templates.Draft.model_validate(row.draft)
        return TemplateView(
            id=row.id,
            version=row.version,
            draft=draft,
            missing=templates.missing(draft),
            used=await templates.is_used(db, row.id),
        )

    @routes.get("/templates")
    async def list_templates(
        _: Employer,
        find: Annotated[str, Query_(max_length=200)] = "",
        show: templates.Show = "all",
        after: str | None = None,
    ) -> TemplatePage:
        query = Query(Template).filter(*templates.matching(find, show)).order_by("-created_at")
        async with sessions() as db:
            page = await _page(query, db, after)
            counted = await hiring.counts_by_template(db, [row.id for row in page.rows])
        rows = [
            TemplateRow(
                id=row.id,
                title=row.draft["title"],
                questions=len(row.draft["questions"]),
                minutes=row.draft["minutes"],
                level=row.draft.get("level", 1),
                made_at=row.created_at,
                **counted.get(row.id, {}),
            )
            for row in page.rows
        ]
        return TemplatePage(rows=rows, next=page.next)

    @routes.post("/templates")
    async def new_template(by: Employer) -> TemplateView:
        async with database() as db:
            now = await choices(db, settings)
            start = templates.Draft(
                company=now.company, minutes=now.minutes, follow_ups=now.follow_ups, level=now.level
            )
            return await shown(db, await templates.new_template(db, by, start))

    @routes.get("/templates/{template_id}")
    async def read_template(_: Employer, template_id: UUID) -> TemplateView:
        async with database() as db:
            return await shown(db, await templates.find_template(db, template_id))

    @routes.put("/templates/{template_id}")
    async def save_template(by: Employer, template_id: UUID, given: SaveTemplate) -> TemplateView:
        async with database() as db:
            row = await templates.save_template(db, template_id, given.version, given.draft, by)
            return await shown(db, row)

    @routes.delete("/templates/{template_id}")
    async def delete_template(by: Employer, template_id: UUID) -> None:
        async with database() as db:
            await templates.delete_template(db, template_id, by)

    # Candidates

    def link_of(key: str) -> str:
        return f"{settings.public_url.rstrip('/')}/interview#{key}"

    def row_of(row: Interview) -> InterviewRow:
        return InterviewRow(
            id=row.id,
            title=row.plan.get("title", ""),
            name=row.name or row.email,
            email=row.email,
            state=hiring.stage_of(row),
            forward=row.forward,
            link_ended=row.expires_at <= datetime.now(UTC),
            invited_at=row.created_at,
            finished_at=row.finished_at,
        )

    @routes.post("/templates/{template_id}/invite")
    async def invite(by: Employer, template_id: UUID, given: Invitation) -> Invited:
        open_for = timedelta(days=given.days)
        async with database() as db:
            keep_days = (await choices(db, settings)).keep_days
            interview_id, key = await hiring.invite(
                db,
                template_id,
                given.name.strip(),
                given.email,
                open_for,
                keep_days,
                by,
            )
        return Invited(id=interview_id, link=link_of(key))

    @routes.get("/overview")
    async def overview(_: Employer) -> Overview:
        async with sessions() as db:
            counted = await hiring.counts(db)
            rows = await hiring.waiting_requests(db, limit=MOST_REQUESTS)
        requests = []
        for row in rows:
            wants: list[Literal["person", "link"]] = []
            if row.person_asked_at and not row.person_arranged_at:
                wants.append("person")
            if row.link_asked_at:
                wants.append("link")
            about = row_of(row)
            requests += [
                CandidateRequest(
                    id=row.id, name=about.name, email=row.email, title=about.title, wants=want
                )
                for want in wants
            ]
        return Overview(counts=counted, requests=requests)

    @routes.get("/interviews")
    async def list_interviews(
        _: Employer,
        show: hiring.Show = "all",
        template: UUID | None = None,
        after: str | None = None,
    ) -> InterviewPage:
        query = Query(Interview).filter(**hiring.SHOW[show]).order_by("-created_at")
        if template is not None:
            query = query.filter(template_id=template)
        async with sessions() as db:
            page = await _page(query, db, after)
        return InterviewPage(rows=[row_of(row) for row in page.rows], next=page.next)

    @routes.get("/interviews/{interview_id}")
    async def read_interview(_: Employer, interview_id: UUID) -> Report:
        async with database() as db:
            row = await hiring.find_interview(db, interview_id)
            events = await hiring.record_of(db, interview_id)
        decision = None
        if row.forward is not None and row.decided_at and row.decided_by:
            decision = Decision(
                forward=row.forward,
                message=row.decision_message,
                by=row.decided_by,
                at=row.decided_at,
            )
        return Report(
            **row_of(row).model_dump(),
            minutes=round(Progress.model_validate(row.progress).used / 60),
            extra_time=row.extra_time,
            ended_early=any(e.kind == "finished" and e.data["early"] for e in events),
            questions=conversation(Plan.model_validate(row.plan), events),
            decision=decision,
            delete_at=privacy.delete_at(row),
        )

    @routes.post("/interviews/{interview_id}/link")
    async def new_link(by: Employer, interview_id: UUID, given: NewLink) -> Link:
        async with database() as db:
            key = await hiring.new_link(db, interview_id, timedelta(days=given.days), by)
        return Link(link=link_of(key))

    @routes.post("/interviews/{interview_id}/end-link")
    async def end_link(by: Employer, interview_id: UUID) -> None:
        async with database() as db:
            await hiring.end_link(db, interview_id, by)

    @routes.post("/interviews/{interview_id}/arranged")
    async def arranged(by: Employer, interview_id: UUID) -> None:
        async with database() as db:
            await hiring.person_arranged(db, interview_id, by)

    @routes.post("/interviews/{interview_id}/decision")
    async def decide(email: Employer, interview_id: UUID, given: NewDecision) -> Report:
        async with database() as db:
            await hiring.decide(db, interview_id, given.forward, given.message.strip(), email)
        return await read_interview(email, interview_id)

    @routes.post("/interviews/{interview_id}/export")
    async def export(by: Employer, interview_id: UUID) -> dict[str, Any]:
        async with database() as db:
            row = await hiring.find_interview(db, interview_id)
            events = await hiring.record_of(db, interview_id)
            note(db, by, "exported", interview_id, row.plan.get("title", ""))
            return privacy.copy_for_employer(row, events)

    @routes.delete("/interviews/{interview_id}")
    async def delete_interview(by: Employer, interview_id: UUID) -> None:
        async with database() as db:
            await privacy.delete_interview(db, interview_id, by)

    @routes.get("/changes")
    async def changes(_: Employer, after: str | None = None) -> ChangePage:
        async with sessions() as db:
            page = await _page(Query(Change).order_by("-id"), db, after)
            lines = await hiring.describe(db, page.rows)
        rows = [
            ChangeRow(
                at=line.change.at,
                by=line.change.by,
                action=line.change.action,
                about=line.title,
                name=line.name,
                interview_id=line.change.subject_id if line.name else None,
            )
            for line in lines
        ]
        return ChangePage(rows=rows, next=page.next)

    return routes


async def _page[M: Base](query: Query[M], db: AsyncSession, after: str | None) -> Page[M]:
    try:
        return await query.page(db, size=PAGE, after=after)
    except BadQuery:
        raise HTTPException(422, "bad_request") from None
