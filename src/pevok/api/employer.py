"""What the employer's pages may ask for.

Every request needs the X-Pevok header. Browsers do not let another website send it, so the
session cookie cannot be used from there. Everything about candidates needs a full sign-in.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from fastapi import Query as Query_
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.accounts import accounts as people
from pevok.accounts.accounts import EMPLOYER_SESSION, Accounts
from pevok.ai import credentials
from pevok.ai.chosen import AiTestResult, ChosenAI, Connections, LimitReached, ProviderView, own_ai
from pevok.ai.deeper import Prepared
from pevok.ai.planning import Planned
from pevok.ai.use import used
from pevok.api.account import account_step, add_account_routes, our_page
from pevok.api.logo import address, sent_picture
from pevok.api.sign_in import NewAccount, SignInCookie, device_name, refusal
from pevok.core.config import Settings
from pevok.core.email import clean_email
from pevok.core.text import Storable
from pevok.db.engine import Sessions
from pevok.db.query import BadQuery, Page, Query
from pevok.db.tables import Base, Change, Interview, Template
from pevok.events.changes import note
from pevok.interviews import dashboard as numbers
from pevok.interviews import hiring, privacy, templates, watch
from pevok.interviews.company import Choices, Model, choices, choose, logo, set_logo
from pevok.interviews.conductor import Important, Plan, Progress
from pevok.interviews.findings import Finding, findings, last_unread
from pevok.interviews.important import chosen
from pevok.interviews.report import QuestionReport, conversation
from pevok.interviews.run import Refused, still_reading
from pevok.providers import catalog
from pevok.providers.chat import PROVIDERS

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
    ai: bool
    """Whether an AI writes follow-ups."""
    company: str = ""
    logo: str | None = None


class AiUseView(BaseModel):
    """How much AI was used this month."""

    requests: int
    tokens: int


class KeyChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str
    code: str = Field(max_length=20, repr=False)
    key: SecretStr | None


def private_connection(request: Request) -> bool:
    """Whether a key can be typed here without crossing a network unencrypted.

    Browsers always send Origin with a change, and a page cannot alter it. It is the address the
    person sees, so it stays right behind Docker and proxies, which hide the browser's own address.
    """
    local = {"localhost", "127.0.0.1", "::1"}
    if origin := request.headers.get("origin"):
        seen = urlsplit(origin)
        return seen.scheme == "https" or seen.hostname in local
    return request.url.scheme == "https" or (
        request.url.hostname in local
        and request.client is not None
        and request.client.host in local
    )


class AiTest(BaseModel):
    model: Model


class CompanyView(Choices):
    providers: list[ProviderView]
    used: AiUseView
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


class TemplateView(BaseModel):
    id: UUID
    version: int
    draft: templates.Draft
    missing: list[str]
    important: list[Important]
    """What the report will show first: their choice, or what we suggest."""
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


class ReviewVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)


class PrepareRequest(ReviewVersion):
    model: Model


class PlanRequest(PrepareRequest):
    rewrite: int | None = Field(default=None, ge=0, le=5)
    guidance: Annotated[Storable, Field(max_length=500)] | None = None
    add: bool = False
    """One more question. Here `guidance` is what it should be about."""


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
    live: int
    """How many interviews are going on now."""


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
    findings: list[Finding]
    decision: Decision | None
    delete_at: datetime | None
    """When it goes away by itself, if it does."""


class LivePage(BaseModel):
    rows: list[watch.LiveCard]


class NewHint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Annotated[Storable, Field(min_length=1, max_length=100)]
    """The question it was written for. The candidate may have moved on meanwhile."""
    text: Annotated[
        Storable,
        BeforeValidator(lambda text: " ".join(text.split()) if isinstance(text, str) else text),
        Field(min_length=1, max_length=300, repr=False),
    ]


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


def employer_routes(sessions: Sessions, settings: Settings, ai: ChosenAI) -> APIRouter:
    accounts = Accounts(sessions, settings.secret_key, "employer")
    cookie = SignInCookie(EMPLOYER_SESSION, settings)

    routes = APIRouter(prefix="/api/employer", dependencies=[Depends(our_page)])

    async def signed_in(token: Token = None) -> str:
        async with sessions() as db:
            found = await people.signed_in_as(db, "employer", token)
        if found is None or found[1] != "ready":
            raise refusal(people.Refused("sign_in_first"))
        return found[0]

    Employer = Annotated[str, Depends(signed_in)]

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
                return Me(email=None, account="none", signed_in=False, ai=False)
            name = await people.name_of(db, "employer", found[0])
            chosen, picture = await choices(db, settings), await logo(db)
        return Me(
            email=found[0],
            name=name,
            account=found[1],
            signed_in=True,
            ai=chosen.model is not None,
            company=chosen.company,
            logo=address(picture),
        )

    @routes.get("")
    async def read(given: Given, token: Token = None) -> Me:
        if given is None:
            return await me(token)
        async with sessions() as db:
            email = await people.invited_employer(db, given.credentials)
        return Me(email=email, account="none", signed_in=False, ai=False)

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

    add_account_routes(routes, sessions, accounts, cookie, "employer", EMPLOYER_SESSION, me, Me)

    # What the company chose

    @routes.get("/settings")
    async def read_settings(_: Employer) -> CompanyView:
        async with sessions() as db:
            providers = ai.providers(await credentials.saved(db, settings))
            now, picture, use = await choices(db, settings), await logo(db), await used(db)
        return CompanyView(
            **now.model_dump(),
            providers=providers,
            used=AiUseView(requests=use.requests, tokens=use.tokens),
            logo=address(picture),
        )

    @routes.put("/settings")
    async def save_settings(by: Employer, given: Choices) -> CompanyView:
        async with sessions() as db:
            keys = await credentials.saved(db, settings)
        for model in (given.model, given.backup):
            if model and (why_not := ai.why_not(model, keys)):
                raise HTTPException(409, why_not)
        async with sessions.begin() as db:
            await choose(db, given, by)
        return await read_settings(by)

    @routes.post("/settings/ai-test")
    async def test_ai(_: Employer, given: AiTest) -> AiTestResult:
        """Sends a made-up answer. It can cost a little, so it counts towards the limit."""
        async with sessions() as db:
            keys = await credentials.saved(db, settings)
        if why_not := ai.why_not(given.model, keys):
            raise HTTPException(409, why_not)
        try:
            return await ai.check(given.model)
        except LimitReached:
            raise HTTPException(409, "ai_limit") from None

    @routes.get("/settings/models/{provider}")
    async def models(_: Employer, provider: str) -> catalog.Catalog:
        if provider not in PROVIDERS:
            raise HTTPException(404, "unknown")
        async with sessions() as db:
            keys = await credentials.saved(db, settings)
        key = credentials.server_key(settings, provider) or keys.get(provider, "")
        if not key and provider not in ("ollama", "own"):
            raise HTTPException(409, "no_ai_key")
        return await catalog.discover(provider, key, own_ai(settings))

    @routes.post("/settings/ai-key")
    async def change_key(
        request: Request, by: Employer, given: KeyChange, token: Token = None
    ) -> CompanyView:
        if not private_connection(request):
            raise HTTPException(403, "https_required")
        provider = given.provider
        if provider not in PROVIDERS or provider == "ollama":
            raise HTTPException(422, "bad_request")
        if credentials.server_key(settings, provider):
            raise HTTPException(409, "server_key")
        key = given.key.get_secret_value().strip() if given.key is not None else None
        if key is not None and (
            not key or len(key) > 4096 or not key.isascii() or not key.isprintable()
        ):
            raise HTTPException(422, "bad_request")
        with account_step():
            await accounts.verify_code(by, token, given.code)
        if key:
            checked = await catalog.discover(provider, key, own_ai(settings))
            if checked.error:
                raise HTTPException(409, checked.error)
        async with sessions.begin() as db:
            await credentials.store(db, settings, provider, key)
            verb = "Saved" if key else "Removed"
            note(db, by, "settings_changed", about=f"{verb} {PROVIDERS[provider].name} key")
        return await read_settings(by)

    @routes.post("/settings/ollama/download")
    async def pull(_: Employer) -> StreamingResponse:
        found = await catalog.discover("ollama", "", None)
        if not found.suggested:
            raise HTTPException(409, found.error or "not_empty")

        async def progress() -> AsyncIterator[str]:
            async for event in catalog.download():
                yield json.dumps(event) + "\n"

        return StreamingResponse(progress(), media_type="application/x-ndjson")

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
            important=chosen(draft.important, draft.questions),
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

    @routes.post("/templates/{template_id}/plan")
    async def propose(_: Employer, template_id: UUID, given: PlanRequest) -> Planned:
        async with database() as db:
            row = await templates.find_template(db, template_id)
            if row.version != given.version:
                raise Refused("changed_elsewhere")
            draft = templates.Draft.model_validate(row.draft)
        # Never hold a database connection while waiting for a provider.
        try:
            return await ai.plan(draft, given.model, given.rewrite, given.guidance, given.add)
        except Refused as error:
            raise HTTPException(409, error.code) from None

    @routes.post("/templates/{template_id}/deeper")
    async def prepare(_: Employer, template_id: UUID, given: PrepareRequest) -> Prepared:
        """Nothing is saved. The employer sees them first."""
        async with database() as db:
            row = await templates.find_template(db, template_id)
            if row.version != given.version:
                raise Refused("changed_elsewhere")
            draft = templates.Draft.model_validate(row.draft)
        try:
            return await ai.prepare(draft, given.model)
        except Refused as error:
            raise HTTPException(409, error.code) from None

    @routes.post("/templates/{template_id}/approve")
    async def approve(by: Employer, template_id: UUID, given: ReviewVersion) -> TemplateView:
        async with database() as db:
            row = await templates.find_template(db, template_id, lock=True)
            if row.version != given.version:
                raise Refused("changed_elsewhere")
            draft = templates.approved(templates.Draft.model_validate(row.draft))
            saved = await templates.save_template(db, template_id, given.version, draft, by)
            return await shown(db, saved)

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

    @routes.get("/templates/{template_id}/connections")
    async def connections(_: Employer, template_id: UUID) -> Connections:
        async with database() as db:
            row = await templates.find_template(db, template_id)
            return await ai.connections(
                db, await choices(db, settings), templates.Draft.model_validate(row.draft)
            )

    @routes.post("/templates/{template_id}/invite")
    async def invite(by: Employer, template_id: UUID, given: Invitation) -> Invited:
        open_for = timedelta(days=given.days)
        async with database() as db:
            row = await templates.find_template(db, template_id, lock=True)
            draft = templates.Draft.model_validate(row.draft)
            if templates.missing(draft):
                raise Refused("not_finished")
            chosen = await choices(db, settings)
            checks = await ai.connections(db, chosen, draft)
            if checks.problem or checks.pending:
                raise Refused(checks.problem or "check_ai")
            keep_days = chosen.keep_days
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
            live = await watch.count_going_on(db)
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
        return Overview(counts=counted, requests=requests, live=live)

    @routes.get("/live")
    async def going_on(_: Employer) -> LivePage:
        async with sessions() as db:
            return LivePage(rows=await watch.going_on(db))

    @routes.post("/interviews/{interview_id}/hint", status_code=204)
    async def hint(by: Employer, interview_id: UUID, given: NewHint) -> None:
        async with database() as db:
            await watch.give_hint(db, interview_id, given.question, given.text, by)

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
            plan = Plan.model_validate(row.plan)
            reading = await still_reading(db, interview_id, last_unread(plan, events))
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
            questions=conversation(plan, events),
            findings=findings(plan, events, reading),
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
