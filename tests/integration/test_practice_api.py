"""Practising alone: accounts, a written practice, and saved answers."""

import base64
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select, update

from pevok.accounts.accounts import reset_practice
from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.db.tables import Account, Practice, PracticeAnswer, SavedAnswer
from tests.integration.conftest import StartServer
from tests.integration.test_accounts_api import PASSWORD, code_now
from tests.integration.test_query import queries

AMA, BEN = "ama@example.com", "ben@example.com"


@pytest.fixture(autouse=True)
def switched_on(settings: Settings) -> None:
    settings.practice = True


class Learner:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def post(self, path: str, **body: Any) -> httpx.Response:
        return await self.http.post(f"/api/practice{path}", json=body)

    async def ok(self, path: str, **body: Any) -> Any:
        reply = await self.post(path, **body)
        assert reply.is_success, reply.text
        return reply.json()

    async def get(self, path: str, **params: Any) -> Any:
        reply = await self.http.get(f"/api/practice{path}", params=params)
        assert reply.status_code == 200, reply.text
        return reply.json()

    async def start(self, **changes: Any) -> Any:
        body = {"title": "Nurse", "level": 0, "kinds": ["past"], "minutes": 10, "real": False}
        return await self.ok("/practices", **{**body, **changes})

    async def answer(self, practice: Any, number: int, text: str, message: str = "") -> Any:
        return await self.post(
            f"/practices/{practice['id']}/answer",
            number=number,
            text=text,
            message_id=message or str(uuid4()),
        )


@asynccontextmanager
async def stranger(host: str) -> AsyncIterator[Learner]:
    async with httpx.AsyncClient(base_url=f"http://{host}", headers={"X-Pevok": "1"}) as http:
        yield Learner(http)


@asynccontextmanager
async def learner(host: str, email: str = AMA) -> AsyncIterator[Learner]:
    async with stranger(host) as person:
        await person.ok("/account", name="Ama Mensah", email=email, password=PASSWORD)
        yield person


async def test_it_is_off_unless_switched_on(start_server: StartServer, settings: Settings) -> None:
    settings.practice = False
    async with stranger(await start_server()) as person:
        assert (await person.http.get("/api/practice")).status_code == 404


async def test_an_account_needs_no_phone_app(start_server: StartServer) -> None:
    async with stranger(await start_server()) as ama:
        assert (await ama.get(""))["signed_in"] is False
        weak = await ama.post("/account", name="Ama", email=AMA, password="short")
        assert weak.json()["detail"] == "weak_password"
        bad = await ama.post("/account", name="Ama", email="ama@example", password=PASSWORD)
        assert bad.status_code == 422
        me = await ama.ok("/account", name=" Ama ", email="AMA@example.com ", password=PASSWORD)
        assert (me["name"], me["email"], me["account"], me["signed_in"]) == (
            "Ama",
            AMA,
            "ready",
            True,
        )
        again = await ama.post("/account", name="Eve", email=AMA, password=PASSWORD)
        assert (again.status_code, again.json()["detail"]) == (409, "account_exists")
        await ama.ok("/account/sign-out")
        assert (await ama.get(""))["signed_in"] is False
        wrong = await ama.post("/account/sign-in", email=AMA, password="not this one at all")
        assert wrong.json()["detail"] == "wrong_sign_in"
        assert (await ama.ok("/account/sign-in", email=AMA, password=PASSWORD))["signed_in"]


async def test_a_phone_app_can_be_added(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        assert (await ama.get("/account/security"))["phone"] is False
        app = await ama.ok("/account/phone", password=PASSWORD)
        secret = base64.b32decode(app["key"])
        codes = (await ama.ok("/account/phone/confirm", code=code_now(secret)))["codes"]
        assert len(codes) == 8
        assert (await ama.get("/account/security"))["phone"] is True
        assert (await ama.get(""))["account"] == "ready"
        await ama.ok("/account/sign-out")
        refused = await ama.post("/account/sign-in", email=AMA, password=PASSWORD)
        assert refused.status_code == 403, "The password alone is no longer enough"
        await ama.ok("/account/sign-in", email=AMA, password=PASSWORD, backup_code=codes[0])


async def test_nothing_opens_without_signing_in(start_server: StartServer) -> None:
    async with stranger(await start_server()) as eve:
        for path in ("/practices", "/overview", "/saved", "/data", f"/practices/{uuid4()}"):
            reply = await eve.http.get(f"/api/practice{path}")
            assert (reply.status_code, reply.json()["detail"]) == (403, "sign_in_first"), path
        async with httpx.AsyncClient(base_url=eve.http.base_url) as other_site:
            assert (await other_site.get("/api/practice")).status_code == 403
        assert len((await eve.get("/questions"))["questions"]) == 25


async def test_a_whole_practice(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start()
        assert (made["state"], made["at"], len(made["questions"])) == ("open", 0, 3)
        first = made["questions"][0]
        assert len(first["checks"]) == 3 and first["opening"] and first["answers"] == []

        now = (await ama.answer(made, 0, "I called him.")).json()
        assert now["at"] == 0, "They may try again before going on"
        assert [a["text"] for a in now["questions"][0]["answers"]] == ["I called him."]
        now = (await ama.answer(made, 0, "I called him and listened.")).json()
        assert len(now["questions"][0]["answers"]) == 2

        now = await ama.ok(f"/practices/{made['id']}/next", number=0)
        assert now["at"] == 1
        now = await ama.ok(f"/practices/{made['id']}/next", number=0)
        assert now["at"] == 1, "Pressing twice moves on once"
        await ama.ok(f"/practices/{made['id']}/next", number=1)
        now = await ama.ok(f"/practices/{made['id']}/next", number=2)
        assert now["state"] == "finished"
        late = (await ama.answer(made, 1, "An answer to the one I skipped")).json()
        assert late["questions"][1]["answers"][0]["text"].startswith("An answer")


async def test_a_resend_is_saved_once(start_server: StartServer, sessions: Sessions) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start()
        for _ in range(2):
            assert (await ama.answer(made, 0, "Once", "same-message")).status_code == 200
        async with sessions() as db:
            assert await db.scalar(select(func.count()).select_from(PracticeAnswer)) == 1


async def test_like_the_real_one(start_server: StartServer, sessions: Sessions) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start(real=True)
        now = (await ama.answer(made, 0, "My only try", "m1")).json()
        assert now["at"] == 1
        assert (await ama.answer(made, 0, "My only try", "m1")).json()["at"] == 1
        second = await ama.answer(made, 0, "Another try")
        assert second.json()["detail"] == "not_this_question"
        assert (await ama.post(f"/practices/{made['id']}/pause", draft="")).status_code == 409
        async with sessions.begin() as db:
            started = Practice.seen_at - timedelta(minutes=11)
            await db.execute(update(Practice).values(seen_at=started))
        late = await ama.answer(made, 1, "Too late")
        assert late.json()["detail"] == "time_up"
        now = await ama.get(f"/practices/{made['id']}")
        assert (now["state"], now["used"]) == ("finished", 600)


async def test_carry_on_later(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start()
        await ama.ok(f"/practices/{made['id']}/pause", draft="Half a sent")
        held = (await ama.get("/overview"))["open"]
        assert (held["id"], held["draft"], held["at"], held["running"]) == (
            made["id"],
            "Half a sent",
            0,
            False,
        )
        now = await ama.ok(f"/practices/{made['id']}/resume")
        assert (now["running"], now["draft"]) == (True, "Half a sent")
        now = (await ama.answer(made, 0, "Half a sentence no more")).json()
        assert now["draft"] == ""


async def test_ending_early(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start()
        await ama.answer(made, 0, "One is enough")
        assert (await ama.ok(f"/practices/{made['id']}/end"))["state"] == "finished"
        assert (await ama.get("/overview"))["open"] is None
        [row] = (await ama.get("/practices"))["rows"]
        assert (row["title"], row["questions"], row["answered"]) == ("Nurse", 3, 1)


async def test_chosen_questions(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start(question_ids=["k1", "s3"], level=2)
        assert [q["id"] for q in made["questions"]] == ["k1", "s3"]
        for wrong in (["nope"], ["k1", "k1"]):
            refused = await ama.post("/practices", title="A", level=0, question_ids=wrong)
            assert refused.status_code == 422
        await ama.answer(made, 0, "I would listen")
        assert (await ama.get("/overview"))["tried"] == ["k1"]


async def test_the_next_practice_has_new_questions(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        first = await ama.start(minutes=5)
        await ama.answer(first, 0, "Done")
        second = await ama.start(minutes=5)
        assert first["questions"][0]["id"] != second["questions"][0]["id"]


async def test_a_guests_answer_is_kept(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        kept = await ama.ok("/practices/keep", question_id="s3", text="I am a nurse", seconds=70)
        assert (kept["state"], kept["used"]) == ("finished", 70)
        assert kept["questions"][0]["answers"][0]["text"] == "I am a nurse"


async def test_saved_answers(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start(question_ids=["s3"])
        await ama.answer(made, 0, "I am a nurse", "m1")
        for _ in range(2):
            saved = await ama.ok("/saved", practice_id=made["id"], message_id="m1")
        assert (saved["text"], saved["kind"]) == ("I am a nurse", "screen")
        assert len((await ama.get("/saved"))["rows"]) == 1
        shown = await ama.get(f"/practices/{made['id']}")
        assert shown["questions"][0]["answers"][0]["saved"] is True
        changed = await ama.http.put(
            f"/api/practice/saved/{saved['id']}", json={"text": "I am a good nurse", "note": "Slow"}
        )
        assert changed.json()["note"] == "Slow"
        assert len((await ama.get("/saved", find="GOOD"))["rows"]) == 1
        assert (await ama.get("/saved", find="%"))["rows"] == []
        assert (await ama.get("/saved", kind="case"))["rows"] == []
        await ama.http.delete(f"/api/practice/practices/{made['id']}")
        assert len((await ama.get("/saved"))["rows"]) == 1, "Saved answers outlive the practice"
        await ama.http.delete(f"/api/practice/saved/{saved['id']}")
        assert (await ama.get("/saved"))["rows"] == []


async def test_nobody_reads_anyone_elses(start_server: StartServer) -> None:
    host = await start_server()
    async with learner(host) as ama, learner(host, BEN) as ben:
        made = await ama.start()
        await ama.answer(made, 0, "Private words", "m1")
        saved = await ama.ok("/saved", practice_id=made["id"], message_id="m1")
        for path in ("", "/next", "/end", "/pause", "/resume", "/draft", "/answer"):
            url = f"/api/practice/practices/{made['id']}{path}"
            body = {"number": 0, "draft": "", "text": "x", "message_id": "m2"}
            reply = await (ben.http.post(url, json=body) if path else ben.http.get(url))
            assert reply.status_code == 404, path
        copy = await ben.post("/saved", practice_id=made["id"], message_id="m1")
        assert copy.status_code == 404
        for gone in (f"practices/{made['id']}", f"saved/{saved['id']}"):
            assert (await ben.http.delete(f"/api/practice/{gone}")).status_code == 404
        assert "Private" not in (await ben.http.get("/api/practice/data")).text
        assert (await ben.get("/practices"))["rows"] == []


async def test_a_practice_account_opens_nothing_else(start_server: StartServer) -> None:
    async with learner(await start_server()) as ama:
        cookie = {"Cookie": f"pevok_employer={ama.http.cookies['pevok_practice']}"}
        reply = await ama.http.get("/api/employer/dashboard", headers=cookie)
        assert reply.status_code == 403


async def test_taking_and_deleting_everything(
    start_server: StartServer, sessions: Sessions
) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start(question_ids=["s3"])
        await ama.answer(made, 0, "I am a nurse", "m1")
        await ama.ok("/saved", practice_id=made["id"], message_id="m1")
        data = await ama.get("/data")
        assert data["practices"][0]["questions"][0]["answers"][0]["text"] == "I am a nurse"
        assert data["saved_answers"][0]["text"] == "I am a nurse"
        await ama.http.delete("/api/practice/data")
        assert (await ama.get("/practices"))["rows"] == []
        assert (await ama.get("/saved"))["rows"] == []
        await ama.start()
        wrong = await ama.post("/account/delete", password="not this one at all")
        assert wrong.status_code == 403
        assert (await ama.post("/account/delete", password=PASSWORD)).is_success
        assert (await ama.get(""))["signed_in"] is False
        async with sessions() as db:
            for table in (Account, Practice, PracticeAnswer, SavedAnswer):
                assert await db.scalar(select(func.count()).select_from(table)) == 0


async def test_a_lost_password_keeps_the_answers(
    start_server: StartServer, sessions: Sessions
) -> None:
    async with learner(await start_server()) as ama:
        await ama.start()
        async with sessions.begin() as db:
            assert await reset_practice(db, "nobody@example.com") is None
            password = await reset_practice(db, AMA)
        assert password
        assert (await ama.get(""))["signed_in"] is False
        await ama.ok("/account/sign-in", email=AMA, password=password)
        assert len((await ama.get("/practices"))["rows"]) == 1


async def test_lists_ask_the_database_a_fixed_number_of_times(
    start_server: StartServer, sessions: Sessions
) -> None:
    async with learner(await start_server()) as ama:
        made = await ama.start()
        await ama.answer(made, 0, "One")
        with queries() as few:
            await ama.get("/practices")
        for _ in range(4):
            await ama.answer(await ama.start(), 0, "More")
        with queries() as many:
            await ama.get("/practices")
        assert len(few) == len(many)
