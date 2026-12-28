"""Deleting, exporting, and the change log."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select, update

from pevok.accounts.accounts import remove_account
from pevok.db.engine import Sessions
from pevok.db.tables import Account, AnswerMessage, Change, Event, Interview
from pevok.interviews.access import new_interview
from pevok.interviews.privacy import delete_old
from pevok.interviews.run import NEXT_STEP, TIME_UP, handlers
from tests.integration.conftest import StartServer
from tests.integration.helpers import EMAIL, plan
from tests.integration.test_accounts_api import browser
from tests.integration.test_employer_api import BOSS, answered, employer
from tests.integration.test_query import queries


async def total(sessions: Sessions, table: Any) -> int:
    async with sessions() as db:
        return (await db.execute(select(func.count()).select_from(table))).scalar_one()


async def actions(boss: Any) -> list[str]:
    return [row["action"] for row in (await boss.get("/changes"))["rows"]]


async def test_an_employer_deletes_a_candidate(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        interview, key = await boss.invite(await boss.template())
        async with browser(host, key) as sam:
            await sam.sign_up()
            await answered(sessions, interview, "Words that must go")
            gone = await boss.http.delete(f"/api/employer/interviews/{interview}")
            assert gone.status_code == 200
            assert (await sam.http.get("/api/candidate")).status_code == 401
        assert (await boss.http.get(f"/api/employer/interviews/{interview}")).status_code == 404
        again = await boss.http.delete(f"/api/employer/interviews/{interview}")
        assert again.status_code == 404
        latest = (await boss.get("/changes"))["rows"][0]
        assert (latest["action"], latest["by"], latest["about"]) == (
            "candidate_deleted",
            BOSS,
            "Engineer",
        )
        everything = (await boss.http.get("/api/employer/changes")).text
        assert "Sam Lee" not in everything and EMAIL not in everything
    for table in (Interview, Event, AnswerMessage):
        assert await total(sessions, table) == 0
    async with sessions() as db:
        assert (await db.scalars(select(Account.side))).all() == ["employer"]


async def test_another_interview_keeps_the_account(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        template = await boss.template()
        first, key = await boss.invite(template)
        await boss.invite(template)
        async with browser(host, key) as sam:
            await sam.sign_up()
        await boss.http.delete(f"/api/employer/interviews/{first}")
    async with sessions() as db:
        assert (await db.scalars(select(Account.email).order_by(Account.email))).all() == [
            BOSS,
            EMAIL,
        ]


async def test_a_candidate_takes_a_copy_and_deletes(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        interview, key = await boss.invite(await boss.template())
        async with browser(host, key) as sam:
            for path in ("/export", "/delete"):
                early = await sam.post(path)
                assert (early.status_code, early.json()["detail"]) == (403, "sign_in_first")
            await sam.sign_up()
            await answered(sessions, interview)
            decision = {"forward": False, "message": "Not this time."}
            await boss.post(f"/interviews/{interview}/decision", **decision)
            copy = (await sam.post("/export")).json()
            assert copy["questions"][0]["said"][0]["answer"] == "A shop"
            assert copy["decision"] == decision
            assert copy["email"] == EMAIL
            assert "record" not in copy
            assert BOSS not in str(copy)

            assert (await sam.post("/delete")).status_code == 204
            assert (await sam.http.get("/api/candidate")).status_code == 401
        assert (await boss.get("/interviews"))["rows"] == []
        latest = (await boss.get("/changes"))["rows"][0]
        assert (latest["action"], latest["by"]) == ("candidate_deleted", "candidate")


async def test_a_copy_does_not_show_the_questions_early(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        _, key = await boss.invite(await boss.template())
    async with browser(host, key) as sam:
        await sam.sign_up()
        early = await sam.post("/export")
        assert (early.status_code, early.json()["detail"]) == (409, "not_finished")


async def test_an_employer_exports_everything(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        interview, _ = await boss.invite(await boss.template())
        await answered(sessions, interview)
        await boss.post(f"/interviews/{interview}/decision", forward=True, message="Hi")
        copy = (await boss.post(f"/interviews/{interview}/export")).json()
        assert (copy["name"], copy["title"], copy["decision"]["by"]) == (
            "Sam Lee",
            "Engineer",
            BOSS,
        )
        assert [e["kind"] for e in copy["record"]] == ["question", "answer", "finished", "decided"]
        assert (await actions(boss))[0] == "exported"
        assert (await boss.post(f"/interviews/{uuid4()}/export")).status_code == 404


async def test_the_change_log_says_who_did_what(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        template = await boss.template()
        now = await boss.get(f"/templates/{template}")
        url = f"/api/employer/templates/{template}"
        # Saving while typing is one change, not one for every pause.
        await boss.http.put(url, json={"version": now["version"], "draft": now["draft"]})
        interview, key = await boss.invite(template)
        async with browser(host, key) as sam:
            await sam.post("/person")
        await boss.post(f"/interviews/{interview}/arranged")
        await boss.post(f"/interviews/{interview}/end-link")
        await boss.post(f"/interviews/{interview}/link")
        await answered(sessions, interview)
        await boss.post(f"/interviews/{interview}/decision", forward=True, message="Hello Sam")
        await boss.post(f"/interviews/{interview}/decision", forward=False, message="Sorry")
        assert await actions(boss) == [
            "not_now",
            "moved_forward",
            "new_link",
            "link_ended",
            "person_arranged",
            "invited",
            "questions_changed",
            "interview_made",
            "employer_joined",
            "employer_invited",
        ]
        page = await boss.http.get("/api/employer/changes")
        rows = page.json()["rows"]
        assert (rows[0]["name"], rows[0]["about"], rows[0]["interview_id"]) == (
            "Sam Lee",
            "Engineer",
            interview,
        )
        assert rows[6]["about"] == "Engineer"
        assert "Hello Sam" not in page.text
        assert (rows[-1]["by"], rows[-1]["about"]) == ("command line", BOSS)
        draft = (await boss.post("/templates")).json()["id"]
        await boss.http.delete(f"/api/employer/templates/{draft}")
        assert (await actions(boss))[0] == "interview_deleted"
    async with sessions.begin() as db:
        assert await remove_account(db, "employer", BOSS)
    async with sessions() as db:
        last = (await db.scalars(select(Change).order_by(Change.id.desc()).limit(1))).one()
    assert (last.action, last.about) == ("sign_in_reset", BOSS)


async def test_the_log_comes_in_pages_with_few_queries(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        template = await boss.template()
        for n in range(3):
            await boss.invite(template, f"p{n}@example.com")
        async with sessions.begin() as db:
            db.add_all(Change(by="x", action="exported") for _ in range(60))
        first = await boss.get("/changes")
        assert len(first["rows"]) == 50
        with queries() as asked:
            second = await boss.get("/changes", after=first["next"])
        assert second["next"] is None
        assert [r["name"] for r in second["rows"]].count("Sam Lee") == 3
        assert len(asked) <= 5, asked


async def test_old_interviews_go_away_by_themselves(sessions: Sessions) -> None:
    now = datetime.now(UTC)
    ids: dict[str, UUID] = {}
    async with sessions.begin() as db:
        for name, keep, finished, expires in [
            ("finished long ago", 30, -31, -40),
            ("finished lately", 30, -29, -40),
            ("never opened", 30, None, -31),
            ("still open", 30, None, 1),
            ("kept", None, -900, -900),
        ]:
            made, _ = await new_interview(
                db, plan(), timedelta(days=1), f"{uuid4()}@example.com", name, keep_days=keep
            )
            ids[name] = made
            await db.execute(
                update(Interview)
                .where(Interview.id == made)
                .values(
                    finished_at=now + timedelta(days=finished) if finished else None,
                    expires_at=now + timedelta(days=expires),
                )
            )
    assert await delete_old(sessions) == 2
    async with sessions() as db:
        left = set((await db.scalars(select(Interview.name))).all())
        assert left == {"finished lately", "still open", "kept"}
        notes = (await db.scalars(select(Change))).all()
    assert [(n.action, n.by) for n in notes] == [("candidate_deleted", "Pevok")] * 2


async def test_candidates_are_told_how_long_answers_are_kept(
    start_server: StartServer, sessions: Sessions
) -> None:
    async with sessions.begin() as db:
        _, key = await new_interview(db, plan(), timedelta(days=1), EMAIL, keep_days=30)
    async with browser(await start_server(), key) as sam:
        assert (await sam.info())["keep_days"] == 30


@pytest.mark.parametrize("kind", [NEXT_STEP, TIME_UP])
async def test_a_job_for_a_deleted_interview_ends_quietly(sessions: Sessions, kind: str) -> None:
    await handlers(sessions, None)[kind]({"interview_id": str(uuid4()), "turn": 1})


async def test_deleting_needs_an_employer(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with httpx.AsyncClient(headers={"X-Pevok": "1"}) as http:
        url = f"http://{host}/api/employer"
        assert (await http.delete(f"{url}/interviews/{uuid4()}")).status_code == 403
        assert (await http.get(f"{url}/changes")).status_code == 403
        assert (await http.post(f"{url}/interviews/{uuid4()}/export")).status_code == 403
