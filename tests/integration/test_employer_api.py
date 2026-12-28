import base64
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select, update

from pevok.accounts.accounts import invite_employer
from pevok.db.engine import Sessions
from pevok.db.tables import Account, Event, Interview
from pevok.interviews.run import begin, end, submit_answer
from tests.integration.conftest import StartServer
from tests.integration.test_accounts_api import PASSWORD, browser, code_now
from tests.integration.test_query import queries

BOSS = "alex@example.com"
OURS = {"X-Pevok": "1"}
QUESTION = {
    "id": "a",
    "text": "What did you build?",
    "looking_for": "Who used it",
    "follow_up_about": "",
    "seconds": 60,
    "required": True,
}


class Employer:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def post(self, path: str, **body: Any) -> httpx.Response:
        return await self.http.post(f"/api/employer{path}", json=body)

    async def get(self, path: str, **params: Any) -> Any:
        reply = await self.http.get(f"/api/employer{path}", params=params)
        assert reply.status_code == 200, reply.text
        return reply.json()

    async def template(self, **changes: Any) -> str:
        made = (await self.post("/templates")).json()
        draft = {
            "title": "Engineer",
            "company": "Acme",
            "minutes": 10,
            "follow_ups": 0,
            "questions": [QUESTION],
            **changes,
        }
        body = {"version": made["version"], "draft": draft}
        saved = await self.http.put(f"/api/employer/templates/{made['id']}", json=body)
        assert saved.status_code == 200, saved.text
        return str(made["id"])

    async def invite(self, template: str, email: str = "sam@example.com") -> tuple[str, str]:
        reply = await self.post(f"/templates/{template}/invite", name="Sam Lee", email=email)
        assert reply.status_code == 200, reply.text
        return reply.json()["id"], reply.json()["link"].split("#")[1]


async def setup_key(sessions: Sessions, email: str = BOSS) -> str:
    async with sessions.begin() as db:
        return await invite_employer(db, email)


@asynccontextmanager
async def visitor(host: str) -> AsyncIterator[Employer]:
    async with httpx.AsyncClient(base_url=f"http://{host}", headers=OURS) as http:
        yield Employer(http)


@asynccontextmanager
async def employer(host: str, sessions: Sessions, email: str = BOSS) -> AsyncIterator[Employer]:
    key = await setup_key(sessions, email)
    async with visitor(host) as boss:
        link = {"Authorization": f"Bearer {key}"}
        made = await boss.http.post(
            "/api/employer/account", json={"password": PASSWORD}, headers=link
        )
        assert made.status_code == 200, made.text
        secret = base64.b32decode((await boss.get("/account/authenticator"))["key"])
        assert (await boss.post("/account/authenticator", code=code_now(secret))).is_success
        assert (await boss.post("/account/codes/saved")).json()["account"] == "ready"
        yield boss


async def answered(sessions: Sessions, interview: str, words: str = "A shop") -> None:
    async with sessions.begin() as db:
        found = UUID(interview)
        await db.execute(
            update(Interview).where(Interview.id == found).values(agreed_at=datetime.now(UTC))
        )
        await begin(db, found)
        await submit_answer(db, found, str(uuid4()), 1, words)


async def test_a_setup_link_makes_one_account(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, key = await start_server(), await setup_key(sessions)
    link = {"Authorization": f"Bearer {key}"}
    async with visitor(host) as boss:
        assert (await boss.http.get("/api/employer", headers=link)).json()["email"] == BOSS
        for headers in ({}, {"Authorization": "Bearer wrong"}):
            refused = await boss.http.post(
                "/api/employer/account", json={"password": PASSWORD}, headers=headers
            )
            assert refused.status_code == 401
        weak = await boss.http.post("/api/employer/account", json={"password": "x"}, headers=link)
        assert weak.json()["detail"] == "weak_password"
        made = await boss.http.post(
            "/api/employer/account", json={"password": PASSWORD}, headers=link
        )
        assert made.status_code == 200
        again = await boss.http.post(
            "/api/employer/account", json={"password": PASSWORD}, headers=link
        )
        assert again.status_code == 401


async def test_an_old_setup_link_does_not_work(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, old = await start_server(), await setup_key(sessions)
    await setup_key(sessions)
    async with visitor(host) as boss:
        link = {"Authorization": f"Bearer {old}"}
        assert (await boss.http.get("/api/employer", headers=link)).json()["email"] is None


async def test_nothing_opens_before_every_sign_in_step_is_done(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, key = await start_server(), await setup_key(sessions)
    paths = ["/templates", "/interviews", "/overview", f"/interviews/{uuid4()}"]
    async with visitor(host) as boss:
        for path in paths:
            assert (await boss.http.get(f"/api/employer{path}")).status_code == 403
        link = {"Authorization": f"Bearer {key}"}
        await boss.http.post("/api/employer/account", json={"password": PASSWORD}, headers=link)
        for path in paths:
            assert (await boss.http.get(f"/api/employer{path}")).status_code == 403


async def test_signing_in_again(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        secret_reply = await boss.http.get("/api/employer/account/authenticator")
        assert secret_reply.status_code == 409, "The key is shown only during setup"
        assert (await boss.post("/account/sign-out")).json()["signed_in"] is False
        assert (await boss.http.get("/api/employer/templates")).status_code == 403
        wrong = await boss.post("/account/sign-in", email=BOSS, password=PASSWORD, code="000000")
        unknown = await boss.post("/account/sign-in", email="who@example.com", password=PASSWORD)
        assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json())
        assert wrong.json()["detail"] == "wrong_sign_in"


async def test_a_candidate_account_never_opens_the_employer_side(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        # The candidate uses the employer's own email, which must not help them.
        _, key = await boss.invite(await boss.template(), BOSS)
    async with browser(host, key) as sam:
        await sam.sign_up()
        token = sam.http.cookies["pevok_session"]
        for cookie in ("pevok_session", "pevok_employer"):
            headers = {**OURS, "Cookie": f"{cookie}={token}"}
            reply = await sam.http.get("/api/employer/templates", headers=headers)
            assert reply.status_code == 403


async def test_another_website_cannot_use_the_cookie(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        del boss.http.headers["X-Pevok"]
        assert (await boss.http.get("/api/employer/templates")).status_code == 403
        assert (await boss.post("/templates")).status_code == 403


async def test_editing_a_template(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        made = (await boss.post("/templates")).json()
        assert made["missing"] == ["title", "company", "no_questions"]
        url = f"/api/employer/templates/{made['id']}"
        draft = {**made["draft"], "title": "Engineer", "company": "Acme", "questions": [QUESTION]}
        saved = await boss.http.put(url, json={"version": 1, "draft": draft})
        assert (saved.json()["version"], saved.json()["missing"]) == (2, [])
        late = await boss.http.put(url, json={"version": 1, "draft": draft})
        assert (late.status_code, late.json()["detail"]) == (409, "changed_elsewhere")
        assert (await boss.get(f"/templates/{made['id']}"))["draft"]["title"] == "Engineer"
        # The next one starts with the same company name.
        assert (await boss.post("/templates")).json()["draft"]["company"] == "Acme"
        assert (await boss.http.delete(url)).status_code == 200
        assert (await boss.http.get(url)).status_code == 404


async def test_inviting(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        empty = (await boss.post("/templates")).json()["id"]
        early = await boss.post(f"/templates/{empty}/invite", name="Sam", email="s@example.com")
        assert (early.status_code, early.json()["detail"]) == (409, "not_finished")

        template = await boss.template()
        bad = await boss.post(f"/templates/{template}/invite", name="Sam", email="nope")
        assert bad.status_code == 422
        interview, key = await boss.invite(template)
        async with browser(host, key) as sam:
            assert (await sam.info())["title"] == "Engineer"

        # Changing the template later leaves the invited candidate's questions alone.
        now = await boss.get(f"/templates/{template}")
        draft = {**now["draft"], "title": "Changed"}
        url = f"/api/employer/templates/{template}"
        await boss.http.put(url, json={"version": now["version"], "draft": draft})
        async with browser(host, key) as sam:
            assert (await sam.info())["title"] == "Engineer"
        used = await boss.http.delete(url)
        assert (used.status_code, used.json()["detail"]) == (409, "already_used")

        rows = (await boss.get("/interviews"))["rows"]
        assert [(r["id"], r["name"], r["email"], r["state"]) for r in rows] == [
            (interview, "Sam Lee", "sam@example.com", "invited")
        ]


async def test_a_new_link_ends_the_old_one(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        interview, old = await boss.invite(await boss.template())
        await boss.post(f"/interviews/{interview}/end-link")
        async with browser(host, old) as sam:
            assert (await sam.http.get("/api/candidate")).status_code == 401
            assert (await sam.post("/new-link")).status_code == 204
            assert (await sam.http.post("/api/candidate/new-link", json={})).status_code == 204
        async with browser(host, "made-up") as nobody:
            assert (await nobody.post("/new-link")).status_code == 204
        waiting = (await boss.get("/overview"))["requests"]
        assert [(r["id"], r["wants"]) for r in waiting] == [(interview, "link")]

        link = (await boss.post(f"/interviews/{interview}/link")).json()["link"]
        async with browser(host, link.split("#")[1]) as sam:
            assert (await sam.http.get("/api/candidate")).status_code == 200
        async with browser(host, old) as sam:
            assert (await sam.http.get("/api/candidate")).status_code == 401
        assert (await boss.get("/overview"))["requests"] == []


async def test_a_request_for_a_person(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        interview, key = await boss.invite(await boss.template())
        async with browser(host, key) as sam:
            await sam.post("/person")
        waiting = (await boss.get("/overview"))["requests"]
        assert [(r["name"], r["title"], r["wants"]) for r in waiting] == [
            ("Sam Lee", "Engineer", "person")
        ]
        await boss.post(f"/interviews/{interview}/arranged")
        assert (await boss.get("/overview"))["requests"] == []


async def test_reading_answers_and_deciding(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        template = await boss.template()
        interview, key = await boss.invite(template)
        decision = {"forward": True, "message": "We would like to meet you."}
        early = await boss.post(f"/interviews/{interview}/decision", **decision)
        assert (early.status_code, early.json()["detail"]) == (409, "not_finished")
        async with browser(host, key) as sam:
            await sam.sign_up()
            await answered(sessions, interview)
            assert (await sam.info())["decision"] is None

            assert (await boss.get("/overview"))["counts"] == {
                "all": 1,
                "invited": 0,
                "review": 1,
                "decided": 0,
            }
            listed = (await boss.get("/templates"))["rows"][0]
            assert (listed["invited"], listed["review"], listed["done"]) == (0, 1, 1)
            report = await boss.get(f"/interviews/{interview}")
            assert [f["point"] for f in report["findings"]] == [
                q["looking_for"] for q in report["questions"]
            ]
            assert {f["state"] for f in report["findings"]} <= {
                "not_checked",
                "checking",
                "not_asked",
            }
            assert report["questions"][0]["said"] == [
                {"asked": "What did you build?", "answer": "A shop", "follow_up": False}
            ]
            assert (report["state"], report["ended_early"]) == ("review", False)

            async with sessions.begin() as db:
                await db.execute(update(Interview).values(expires_at=datetime.now(UTC)))
            done = await boss.post(f"/interviews/{interview}/decision", **decision)
            assert done.json()["decision"]["by"] == BOSS
            # Deciding opens the link again, so the candidate can read it.
            assert (await sam.info())["decision"] == decision
        async with browser(host, key) as stranger:
            assert (await stranger.info())["decision"] is None, "Only after signing in"
        for show, count in (("review", 0), ("decided", 1), ("invited", 0), ("all", 1)):
            assert len((await boss.get("/interviews", show=show))["rows"]) == count
    async with sessions() as db:
        kinds = (await db.scalars(select(Event.kind).order_by(Event.seq))).all()
    assert kinds[-1] == "decided"


async def test_stopping_early_is_shown(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        two = [QUESTION, {**QUESTION, "id": "b"}]
        interview, _ = await boss.invite(await boss.template(questions=two))
        await answered(sessions, interview)
        async with sessions.begin() as db:
            await end(db, UUID(interview))
        assert (await boss.get(f"/interviews/{interview}"))["ended_early"] is True


async def test_long_lists_come_in_pages_one_after_another(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        template = await boss.template()
        now = datetime.now(UTC)
        async with sessions.begin() as db:
            for n in range(120):
                db.add(
                    Interview(
                        key_fingerprint=str(n),
                        email=f"p{n}@example.com",
                        name=f"P{n}",
                        template_id=UUID(template),
                        plan={"title": "Engineer"},
                        expires_at=now + timedelta(hours=1),
                        created_at=now + timedelta(seconds=n),
                    )
                )
        seen: list[str] = []
        after = None
        while True:
            params = {"template": template} | ({"after": after} if after else {})
            page = await boss.get("/interviews", **params)
            seen += [r["name"] for r in page["rows"]]
            after = page["next"]
            if after is None:
                break
        with queries() as asked:
            await boss.get("/interviews")
        assert len(asked) <= 3, asked
        assert seen == [f"P{n}" for n in reversed(range(120))]
        wrong = await boss.http.get("/api/employer/interviews", params={"after": "nonsense"})
        assert wrong.status_code == 422


@pytest.mark.parametrize("path", ["", "/decision", "/link", "/end-link", "/arranged"])
async def test_an_unknown_interview(
    start_server: StartServer, sessions: Sessions, path: str
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        url = f"/interviews/{uuid4()}{path}"
        if path:
            reply = await boss.post(url, forward=True, message="x")
        else:
            reply = await boss.http.get(f"/api/employer{url}")
        assert reply.status_code == 404


async def test_the_two_sides_have_separate_accounts(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        _, key = await boss.invite(await boss.template(), BOSS)
        async with browser(host, key) as sam:
            await sam.sign_up()
        assert (await boss.get(""))["signed_in"] is True
    async with sessions() as db:
        sides = (await db.scalars(select(Account.side).order_by(Account.side))).all()
    assert sides == ["candidate", "employer"]
