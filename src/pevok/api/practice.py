"""What the practice pages may ask for. Only when `PEVOK_PRACTICE` is on.

Every request needs the X-Pevok header, and everything a person wrote needs their sign-in.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi import Query as Query_
from pydantic import AfterValidator, BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.accounts import accounts as people
from pevok.accounts.accounts import PRACTICE_SESSION, Accounts
from pevok.api.account import account_step, add_account_routes, our_page, proof
from pevok.api.sign_in import SignIn, SignInCookie, device_name, refusal
from pevok.core.config import Settings
from pevok.core.email import clean_email
from pevok.core.text import Storable
from pevok.db.engine import Sessions
from pevok.db.query import BadQuery, Page, Query
from pevok.db.tables import Account, Base, Practice, SavedAnswer
from pevok.practice import run, saved
from pevok.practice.questions import BANK, CHECKS, Check, Kind, Level, choose
from pevok.practice.questions import Question as BankQuestion

PAGE = 30
LATELY = 28
"""Days that the minutes chart covers."""

Words = Annotated[Storable, Field(min_length=1, max_length=20_000)]
Draft = Annotated[Storable, Field(max_length=20_000)]
Title = Annotated[Storable, AfterValidator(str.strip), Field(min_length=1, max_length=80)]
Name = Annotated[Storable, AfterValidator(str.strip), Field(min_length=1, max_length=100)]
MessageId = Annotated[Storable, Field(min_length=1, max_length=100)]
BankId = Annotated[str, AfterValidator(lambda q: _known(q))]
Find = Annotated[str, Query_(max_length=200)]


def _known(question_id: str) -> str:
    if question_id not in BANK:
        raise ValueError("There is no such question")
    return question_id


class Me(BaseModel):
    email: str | None
    name: str = ""
    account: people.Stage
    signed_in: bool


class Join(BaseModel):
    name: Name
    email: Annotated[Storable, AfterValidator(clean_email)]
    password: str = Field(max_length=1000, repr=False)


class Bank(BaseModel):
    checks: dict[str, Check]
    questions: list[BankQuestion]


class NewPractice(BaseModel):
    title: Title
    level: Level = 0
    kinds: Annotated[list[Kind], Field(max_length=5)] = []
    minutes: Annotated[int, Field(ge=5, le=60)] = 10
    question_ids: Annotated[list[BankId], Field(max_length=25)] = []
    """Chosen by hand. Then `kinds` and `minutes` are not used."""
    real: bool = False

    @model_validator(mode="after")
    def _has_questions(self) -> "NewPractice":
        if not self.kinds and not self.question_ids:
            raise ValueError("Choose a kind or some questions")
        if len(set(self.question_ids)) != len(self.question_ids):
            raise ValueError("Choose each question once")
        return self


class Kept(BaseModel):
    question_id: BankId
    text: Words
    seconds: Annotated[int, Field(ge=0, le=3600)] = 0


class Words_(BaseModel):
    draft: Draft


class NewAnswer(BaseModel):
    number: Annotated[int, Field(ge=0, le=100)]
    text: Words
    message_id: MessageId


class Number(BaseModel):
    number: int


class AnswerView(BaseModel):
    message_id: str
    text: str
    at: datetime
    saved: bool


class QuestionView(BaseModel):
    id: str
    kind: Kind
    skill: str
    text: str
    checks: list[Check]
    opening: str
    example: str | None
    answers: list[AnswerView]


class PracticeView(BaseModel):
    id: UUID
    title: str
    level: int
    real: bool
    state: Literal["open", "finished"]
    running: bool
    at: int
    draft: str
    seconds: int
    used: int
    made_at: datetime
    questions: list[QuestionView]


class PracticeRow(BaseModel):
    id: UUID
    title: str
    state: Literal["open", "finished"]
    questions: int
    answered: int
    used: int
    made_at: datetime


class PracticePage(BaseModel):
    rows: list[PracticeRow]
    next: str | None


class Time(BaseModel):
    at: datetime
    seconds: int


class Overview(BaseModel):
    open: PracticeView | None
    """The newest one that is not finished."""
    tried: list[str]
    times: list[Time]


class ToSave(BaseModel):
    practice_id: UUID
    message_id: MessageId


class SavedChange(BaseModel):
    text: Words
    note: Annotated[Storable, AfterValidator(str.strip), Field(max_length=200)] = ""


class SavedView(BaseModel):
    id: UUID
    question_id: str
    question: str
    kind: Kind
    skill: str
    text: str
    note: str
    saved_at: datetime


class SavedPage(BaseModel):
    rows: list[SavedView]
    next: str | None


class Everything(BaseModel):
    name: str
    email: str
    practices: list[PracticeView]
    saved_answers: list[SavedView]


def practice_routes(sessions: Sessions, settings: Settings) -> APIRouter:
    accounts = Accounts(sessions, settings.secret_key, "practice")
    cookie = SignInCookie(PRACTICE_SESSION, settings)
    routes = APIRouter(prefix="/api/practice", dependencies=[Depends(our_page)])

    async def me(token: str | None) -> Me:
        async with sessions() as db:
            found = await people.account_of(db, "practice", token)
        if found is None:
            return Me(email=None, account="none", signed_in=False)
        return Me(email=found.email, name=found.name, account="ready", signed_in=True)

    async def signed_in(request: Request) -> Account:
        async with sessions() as db:
            found = await people.account_of(db, "practice", request.cookies.get(PRACTICE_SESSION))
        if found is None:
            raise refusal(people.Refused("sign_in_first"))
        return found

    Learner = Annotated[Account, Depends(signed_in)]

    @asynccontextmanager
    async def database() -> AsyncIterator[AsyncSession]:
        try:
            async with sessions.begin() as db:
                yield db
        except run.Refused as refused:
            status = 404 if refused.code == "not_found" else 409
            raise HTTPException(status, refused.code) from None

    @routes.get("")
    async def read(request: Request) -> Me:
        return await me(request.cookies.get(PRACTICE_SESSION))

    @routes.post("/account")
    async def join(given: Join, request: Request, response: Response) -> Me:
        with account_step():
            token = await accounts.create(
                given.email,
                given.password,
                device_name(request.headers.get("User-Agent")),
                given.name,
            )
        cookie.set(response, token)
        return await me(token)

    add_account_routes(routes, sessions, accounts, cookie, "practice", PRACTICE_SESSION, me, Me)

    @routes.post("/account/delete")
    async def leave(who: Learner, given: SignIn, request: Request, response: Response) -> None:
        with account_step():
            await accounts.delete(who.email, request.cookies.get(PRACTICE_SESSION), proof(given))
        cookie.remove(response)

    @routes.get("/questions")
    async def bank() -> Bank:
        return Bank(checks=CHECKS, questions=list(BANK.values()))

    # Taking a practice

    async def shown(db: AsyncSession, who: Account, practice_id: UUID) -> PracticeView:
        row = await run.read(db, who.id, practice_id)
        among = [saved.source_of(row.id, a.message_id) for a in row.answers]
        return _view(row, await saved.sources(db, who.id, among))

    @routes.post("/practices")
    async def start(who: Learner, given: NewPractice) -> PracticeView:
        async with database() as db:
            chosen, seconds = given.question_ids, None
            if not chosen:
                how_many = max(1, given.minutes * 60 // run.SECONDS_EACH)
                chosen = choose(given.kinds, how_many, await run.tried(db, who.id))
                seconds = given.minutes * 60
            made = await run.start(
                db, who.id, given.title, given.level, chosen, given.real, seconds
            )
            return await shown(db, who, made)

    @routes.post("/practices/keep")
    async def keep(who: Learner, given: Kept) -> PracticeView:
        async with database() as db:
            made = await run.keep(db, who.id, given.question_id, given.text, given.seconds)
            return await shown(db, who, made)

    @routes.get("/practices")
    async def practices(who: Learner, find: Find = "", after: str | None = None) -> PracticePage:
        query = Query(Practice).filter(account_id=who.id).order_by("-created_at")
        if find.strip():
            query = query.filter(title__icontains=find.strip())
        async with sessions() as db:
            page = await _page(query, db, after)
            counts = await run.answered(db, [row.id for row in page.rows])
        rows = [
            PracticeRow(
                id=row.id,
                title=row.title,
                state=_state(row),
                questions=len(row.questions),
                answered=counts.get(row.id, 0),
                used=round(row.used),
                made_at=row.created_at,
            )
            for row in page.rows
        ]
        return PracticePage(rows=rows, next=page.next)

    @routes.get("/overview")
    async def overview(who: Learner) -> Overview:
        async with database() as db:
            unfinished = (
                Query(Practice)
                .filter(account_id=who.id, finished_at__isnull=True)
                .order_by("-created_at")
            )
            newest = await unfinished.first(db)
            now = await shown(db, who, newest.id) if newest else None
            done = await run.tried(db, who.id)
            lately = await run.times(db, who.id, LATELY)
        return Overview(
            open=now if now and now.state == "open" else None,
            tried=sorted(done),
            times=[Time(at=at, seconds=round(used)) for at, used in lately],
        )

    @routes.get("/practices/{practice_id}")
    async def one(who: Learner, practice_id: UUID) -> PracticeView:
        async with database() as db:
            return await shown(db, who, practice_id)

    @routes.post("/practices/{practice_id}/draft")
    async def draft(who: Learner, practice_id: UUID, given: Words_) -> Number:
        """Answers with the seconds used, so the page's clock stays right."""
        async with database() as db:
            row = await run.keep_draft(db, who.id, practice_id, given.draft)
            return Number(number=round(row.used))

    @routes.post("/practices/{practice_id}/pause")
    async def pause(who: Learner, practice_id: UUID, given: Words_) -> PracticeView:
        async with database() as db:
            await run.pause_it(db, who.id, practice_id, given.draft)
            return await shown(db, who, practice_id)

    @routes.post("/practices/{practice_id}/resume")
    async def resume(who: Learner, practice_id: UUID) -> PracticeView:
        async with database() as db:
            await run.resume(db, who.id, practice_id)
            return await shown(db, who, practice_id)

    @routes.post("/practices/{practice_id}/answer")
    async def answer(who: Learner, practice_id: UUID, given: NewAnswer) -> PracticeView:
        async with database() as db:
            in_time = await run.answer(
                db, who.id, practice_id, given.number, given.text, given.message_id
            )
            now = await shown(db, who, practice_id)
        # Only now, so the end of the practice is saved too.
        if not in_time:
            raise HTTPException(409, "time_up")
        return now

    @routes.post("/practices/{practice_id}/next")
    async def go_on(who: Learner, practice_id: UUID, given: Number) -> PracticeView:
        async with database() as db:
            await run.go_on(db, who.id, practice_id, given.number)
            return await shown(db, who, practice_id)

    @routes.post("/practices/{practice_id}/end")
    async def end(who: Learner, practice_id: UUID) -> PracticeView:
        async with database() as db:
            await run.end(db, who.id, practice_id)
            return await shown(db, who, practice_id)

    @routes.delete("/practices/{practice_id}")
    async def remove(who: Learner, practice_id: UUID) -> None:
        async with database() as db:
            await run.remove(db, who.id, practice_id)

    # Saved answers

    @routes.get("/saved")
    async def list_saved(
        who: Learner, find: Find = "", kind: Kind | None = None, after: str | None = None
    ) -> SavedPage:
        query = Query(SavedAnswer).filter(account_id=who.id).order_by("-created_at")
        if kind:
            query = query.filter(kind=kind)
        if find.strip():
            query = query.filter(saved.matching(find.strip()))
        async with sessions() as db:
            page = await _page(query, db, after)
        return SavedPage(rows=[_saved(row) for row in page.rows], next=page.next)

    @routes.post("/saved")
    async def save(who: Learner, given: ToSave) -> SavedView:
        async with database() as db:
            return _saved(await saved.save(db, who.id, given.practice_id, given.message_id))

    @routes.put("/saved/{saved_id}")
    async def change(who: Learner, saved_id: UUID, given: SavedChange) -> SavedView:
        async with database() as db:
            return _saved(await saved.change(db, who.id, saved_id, given.text, given.note))

    @routes.delete("/saved/{saved_id}")
    async def unsave(who: Learner, saved_id: UUID) -> None:
        async with database() as db:
            await saved.remove(db, who.id, saved_id)

    # Everything of one person

    @routes.get("/data")
    async def take(who: Learner) -> Everything:
        async with sessions() as db:
            taken = await run.everything(db, who.id)
            kept = await saved.everything(db, who.id)
        sources = {row.message_id for row in kept}
        return Everything(
            name=who.name,
            email=who.email,
            practices=[_view(row, sources) for row in taken],
            saved_answers=[_saved(row) for row in kept],
        )

    @routes.delete("/data")
    async def forget(who: Learner) -> None:
        async with sessions.begin() as db:
            await run.remove_all(db, who.id)
            await saved.remove_all(db, who.id)

    return routes


def _state(row: Practice) -> Literal["open", "finished"]:
    return "open" if row.finished_at is None else "finished"


def _view(row: Practice, sources: set[str]) -> PracticeView:
    tries: list[list[AnswerView]] = [[] for _ in row.questions]
    for a in row.answers:
        tries[a.number].append(
            AnswerView(
                message_id=a.message_id,
                text=a.text,
                at=a.at,
                saved=saved.source_of(row.id, a.message_id) in sources,
            )
        )
    return PracticeView(
        id=row.id,
        title=row.title,
        level=row.level,
        real=row.real,
        state=_state(row),
        running=row.seen_at is not None,
        at=row.at,
        draft=row.draft,
        seconds=row.seconds,
        used=round(row.used),
        made_at=row.created_at,
        questions=[
            QuestionView(**q, answers=mine) for q, mine in zip(row.questions, tries, strict=True)
        ],
    )


def _saved(row: SavedAnswer) -> SavedView:
    known: dict[str, Any] = {
        key: getattr(row, key)
        for key in ("id", "question_id", "question", "kind", "skill", "text", "note")
    }
    return SavedView(**known, saved_at=row.created_at)


async def _page[M: Base](query: Query[M], db: AsyncSession, after: str | None) -> Page[M]:
    try:
        return await query.page(db, size=PAGE, after=after)
    except BadQuery:
        raise HTTPException(422, "bad_request") from None
