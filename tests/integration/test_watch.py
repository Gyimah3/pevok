"""A person watches an interview while it goes on. The candidate always sees a sign."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from sqlalchemy import func, select, update
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import InvalidStatus

from pevok.db.engine import Sessions
from pevok.db.tables import Change, Event, Interview, Watcher
from pevok.interviews.conductor import Plan
from pevok.interviews.watch import no_hint, sign_of, start_watching, watchers
from tests.integration.conftest import StartServer
from tests.integration.helpers import COOKIE, begun, plan
from tests.integration.test_employer_api import Employer, employer
from tests.integration.test_live import answer, close_code, get, hello, until


def watched_plan(**more: Any) -> Plan:
    return plan(**more).model_copy(update={"watch": True})


@asynccontextmanager
async def watching(host: str, boss: Employer, uid: UUID) -> AsyncIterator[ClientConnection]:
    cookies = "; ".join(f"{k}={v}" for k, v in boss.http.cookies.items())
    async with connect(f"ws://{host}/watch", additional_headers={"Cookie": cookies}) as ws:
        await ws.send(json.dumps({"type": "watch", "interview": str(uid)}))
        yield ws


async def names(ws: ClientConnection, wanted: list[str]) -> None:
    while (await until(ws, "watched"))["by"] != wanted:
        pass


async def test_words_reach_a_watcher_before_they_are_sent_and_are_never_saved(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, key = await begun(sessions, watched_plan())
    host = await start_server()
    async with (
        employer(host, sessions) as boss,
        connect(f"ws://{host}/live", additional_headers=COOKIE) as sam,
    ):
        await hello(sam, key)
        await names(sam, [])
        async with watching(host, boss, uid) as ws:
            view = await until(ws, "view")
            assert view["question"]["text"] == "Question 1?"
            assert (view["number"], view["questions"], view["online"]) == (1, 3, True)
            await names(sam, [""])
            words = "Half a thought nobody saved"
            await sam.send(json.dumps({"type": "typing", "turn": 1, "text": words}))
            assert await until(ws, "typing") == {"type": "typing", "turn": 1, "text": words}
        await names(sam, [])
    async with sessions() as db:
        saved = [str(e.data) for e in await db.scalars(select(Event))]
        assert not any("Half a thought" in s for s in saved)
        logged = (await db.scalars(select(Change.action))).all()
        assert logged.count("watched") == 1
        assert await db.scalar(select(func.count()).select_from(Watcher)) == 0


async def test_a_watcher_sees_answers_as_they_are_saved(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, key = await begun(sessions, watched_plan())
    host = await start_server()
    async with (
        employer(host, sessions) as boss,
        connect(f"ws://{host}/live", additional_headers=COOKIE) as sam,
        watching(host, boss, uid) as ws,
    ):
        await hello(sam, key)
        await until(ws, "view")
        await sam.send(answer("m1", "I built a shop"))
        while (view := await until(ws, "view"))["number"] != 2:
            pass
        assert view["said"][0]["answer"] == "I built a shop"
        await sam.send(json.dumps({"type": "end"}))
        while not (view := await until(ws, "view"))["finished"]:
            pass


async def test_the_sign_also_works_when_they_use_different_servers(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, key = await begun(sessions, watched_plan())
    one, two = await start_server(), await start_server()
    async with (
        employer(two, sessions) as boss,
        connect(f"ws://{one}/live", additional_headers=COOKIE) as sam,
    ):
        await hello(sam, key)
        await names(sam, [])
        async with watching(two, boss, uid):
            await names(sam, [""])


async def test_nobody_watches_someone_who_was_not_told(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, _ = await begun(sessions)
    host = await start_server()
    async with employer(host, sessions) as boss, watching(host, boss, uid) as ws:
        assert await close_code(ws) == 4409
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Watcher)) == 0


async def test_only_a_signed_in_employer_may_watch(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, _ = await begun(sessions, watched_plan())
    host = await start_server()
    async with connect(f"ws://{host}/watch", additional_headers=COOKIE) as ws:
        await ws.send(json.dumps({"type": "watch", "interview": str(uid)}))
        assert await close_code(ws) == 4403
    async with employer(host, sessions) as boss:
        cookies = "; ".join(f"{k}={v}" for k, v in boss.http.cookies.items())
        with pytest.raises(InvalidStatus):
            async with connect(
                f"ws://{host}/watch",
                additional_headers={"Cookie": cookies},
                origin="https://evil.test",
            ):  # type: ignore[arg-type]
                pass


async def test_a_watcher_who_vanished_leaves_no_sign(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, key = await begun(sessions, watched_plan())
    async with sessions.begin() as db:
        old = datetime.now(UTC) - timedelta(minutes=1)
        db.add(Watcher(interview_id=uid, account="m", name="Maya", last_seen_at=old))
    async with connect(f"ws://{await start_server()}/live", additional_headers=COOKIE) as sam:
        await hello(sam, key)
        await names(sam, [])


async def test_the_live_page_lists_only_what_goes_on_now(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, _ = await begun(sessions, watched_plan())
    async with employer(await start_server(), sessions) as boss:
        async with sessions.begin() as db:
            now = datetime.now(UTC)
            seen = update(Interview).where(Interview.id == uid)
            await db.execute(seen.values(last_seen_at=now, person_asked_at=now))
        (card,) = (await boss.get("/live"))["rows"]
        assert card["number"] == 1
        assert card["questions"] == 3
        assert card["question"] == "Question 1?"
        assert card["asked_for_person"] is True
        assert 0 < card["left"] <= 600
        assert (await boss.get("/overview"))["live"] == 1

        async with sessions.begin() as db:
            await db.execute(seen.values(last_seen_at=now - timedelta(seconds=30)))
        (card,) = (await boss.get("/live"))["rows"]
        assert card["away"] >= 30

        async with sessions.begin() as db:
            await db.execute(seen.values(last_seen_at=now - timedelta(minutes=11)))
        assert (await boss.get("/live"))["rows"] == []
        assert (await boss.get("/overview"))["live"] == 0


async def test_someone_who_was_not_told_is_not_on_the_live_page(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, _ = await begun(sessions)
    async with sessions.begin() as db:
        (await db.get_one(Interview, uid)).last_seen_at = datetime.now(UTC)
    async with employer(await start_server(), sessions) as boss:
        assert (await boss.get("/live"))["rows"] == []
        assert (await boss.get("/overview"))["live"] == 0


async def test_a_watcher_hears_that_the_line_is_alive(
    start_server: StartServer, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("pevok.realtime.watching.SIGN_OF_LIFE", 0.05)
    uid, _ = await begun(sessions, watched_plan())
    host = await start_server()
    async with employer(host, sessions) as boss, watching(host, boss, uid) as ws:
        for _ in range(3):
            assert await until(ws, "here") == {"type": "here"}


async def test_two_people_with_one_name_are_two_and_two_tabs_are_one(sessions: Sessions) -> None:
    uid, _ = await begun(sessions, watched_plan())
    async with sessions.begin() as db:
        for account in ("a@example.com", "a@example.com", "b@example.com"):
            await start_watching(db, uid, account, "Maya")
    async with sessions() as db:
        found = await watchers(db, uid)
    assert len(found) == 3
    assert sign_of(found) == ["Maya", "Maya"]


async def hint(boss: Employer, uid: UUID, text: str, question: str = "q1") -> httpx.Response:
    return await boss.post(f"/interviews/{uid}/hint", text=text, question=question)


async def with_ai(sessions: Sessions, uid: UUID) -> None:
    async with sessions.begin() as db:
        (await db.get_one(Interview, uid)).agreed_ai = ["ollama"]


async def test_a_hint_is_kept_for_the_ai_and_never_reaches_the_candidate(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, key = await begun(
        sessions, plan({"max_follow_ups": 1}, {}).model_copy(update={"watch": True})
    )
    await with_ai(sessions, uid)
    host = await start_server()
    async with (
        employer(host, sessions) as boss,
        connect(f"ws://{host}/live", additional_headers=COOKIE) as sam,
    ):
        assert (await hint(boss, uid, "How they  measured\nit")).status_code == 204
        await hello(sam, key)
        assert (await until(sam, "event"))["kind"] == "question"
        async with sessions() as db:
            kept = await db.scalar(select(Event).where(Event.kind == "hint"))
            assert kept is not None and kept.audience == "employer"
            assert kept.data["text"] == "How they measured it"
            logged = (await db.scalars(select(Change).where(Change.action == "hint_sent"))).one()
            assert "measured" not in logged.about
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.6):
                while (await get(sam))["type"] != "event":
                    pass


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Are they married?", "unfair_hint"),
        ("Ask about your accent", "unfair_hint"),
        ("Ask for a passport", "unfair_hint"),
        ("   ", "bad_request"),
    ],
)
async def test_an_unfair_hint_is_refused(
    start_server: StartServer, sessions: Sessions, text: str, code: str
) -> None:
    uid, _ = await begun(sessions, plan({"max_follow_ups": 1}).model_copy(update={"watch": True}))
    await with_ai(sessions, uid)
    async with employer(await start_server(), sessions) as boss:
        refused = await hint(boss, uid, text)
        assert refused.status_code in (409, 422)
        assert refused.json()["detail"] == code
    async with sessions() as db:
        assert await db.scalar(select(Event).where(Event.kind == "hint")) is None


async def test_a_hint_needs_an_ai_and_room_for_a_follow_up(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, _ = await begun(sessions, watched_plan())
    async with employer(await start_server(), sessions) as boss:
        assert (await hint(boss, uid, "How they tested it")).json()["detail"] == "no_ai"
        await with_ai(sessions, uid)
        assert (await hint(boss, uid, "How they tested it")).json()["detail"] == "no_room"


async def test_a_hint_for_another_question_is_refused(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, _ = await begun(sessions, plan({"max_follow_ups": 1}).model_copy(update={"watch": True}))
    await with_ai(sessions, uid)
    async with employer(await start_server(), sessions) as boss:
        late = await hint(boss, uid, "How they tested it", question="q0")
        assert (late.status_code, late.json()["detail"]) == (409, "next_question")


@pytest.mark.parametrize(("most", "code"), [(1, "no_room"), (2, None)])
async def test_while_the_ai_thinks_a_hint_needs_room_for_one_more(
    sessions: Sessions, most: int, code: str | None
) -> None:
    """The AI already has its notes, so only a later follow-up can use the hint."""
    uid, _ = await begun(
        sessions, plan({"max_follow_ups": most}).model_copy(update={"watch": True})
    )
    await with_ai(sessions, uid)
    async with sessions.begin() as db:
        row = await db.get_one(Interview, uid)
        row.progress = {**row.progress, "status": "thinking", "asked_at": None}
        assert no_hint(row, datetime.now(UTC)) == code
