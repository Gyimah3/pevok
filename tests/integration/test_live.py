"""Talks to a real server over a real WebSocket."""

import asyncio
import json
from datetime import timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from pevok.api.app import create_app
from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.events.log import append
from pevok.interviews.access import new_interview
from tests.integration.conftest import StartServer


async def interview(sessions: Sessions) -> tuple[UUID, str]:
    async with sessions.begin() as db:
        return await new_interview(db, timedelta(hours=1))


async def get(ws: ClientConnection) -> dict[str, Any]:
    async with asyncio.timeout(5):
        message: dict[str, Any] = json.loads(await ws.recv())
        return message


async def until(ws: ClientConnection, kind: str) -> dict[str, Any]:
    while True:
        message = await get(ws)
        if message["type"] == kind:
            return message


async def hello(ws: ClientConnection, key: str, after: int = 0) -> dict[str, Any]:
    await ws.send(json.dumps({"type": "hello", "key": key, "after": after}))
    return await get(ws)


def answer(message_id: str, text: str = "My answer") -> str:
    return json.dumps(
        {"type": "answer", "message_id": message_id, "question_id": "q1", "text": text}
    )


async def close_code(ws: ClientConnection) -> int | None:
    async with asyncio.timeout(5):
        with pytest.raises(ConnectionClosed):
            while True:
                await ws.recv()
    return ws.close_code


async def test_health(start_server: StartServer) -> None:
    host = await start_server()
    async with httpx.AsyncClient() as http:
        assert (await http.get(f"http://{host}/health/live")).status_code == 200
        assert (await http.get(f"http://{host}/health/ready")).json() == {"status": "ready"}


async def test_an_answer_is_saved_before_it_is_confirmed(
    start_server: StartServer, sessions: Sessions
) -> None:
    _, key = await interview(sessions)
    async with connect(f"ws://{await start_server()}/live") as ws:
        assert await hello(ws, key) == {"type": "ready", "after": 0}
        await ws.send(answer("m1"))
        assert await until(ws, "saved") == {"type": "saved", "message_id": "m1", "seq": 1}


async def test_reconnecting_brings_back_only_what_was_missed(
    start_server: StartServer, sessions: Sessions
) -> None:
    uid, key = await interview(sessions)
    host = await start_server()
    async with connect(f"ws://{host}/live") as ws:
        await hello(ws, key)
        await ws.send(answer("m1"))
        await until(ws, "saved")
    async with sessions.begin() as db:
        await append(db, uid, "question", {"text": "Next?"}, "candidate")
    async with connect(f"ws://{host}/live") as ws:
        await hello(ws, key, after=1)
        event = await get(ws)
        assert (event["seq"], event["kind"], event["data"]) == (2, "question", {"text": "Next?"})
        await ws.send(answer("m1"))
        assert (await until(ws, "saved"))["seq"] == 1


async def test_two_servers_share_one_interview(
    start_server: StartServer, sessions: Sessions
) -> None:
    _, key = await interview(sessions)
    one, two = await start_server(), await start_server()
    async with connect(f"ws://{one}/live") as a, connect(f"ws://{two}/live") as b:
        await hello(a, key)
        await hello(b, key)
        await a.send(answer("m1"))
        assert (await until(b, "event"))["seq"] == 1


async def test_a_wrong_key_is_turned_away(start_server: StartServer) -> None:
    async with connect(f"ws://{await start_server()}/live") as ws:
        await ws.send(json.dumps({"type": "hello", "key": "wrong", "after": 0}))
        assert await close_code(ws) == 4401


async def test_silence_is_turned_away(start_server: StartServer) -> None:
    async with connect(f"ws://{await start_server()}/live") as ws:
        assert await close_code(ws) == 4408


async def test_other_websites_are_turned_away(start_server: StartServer) -> None:
    with pytest.raises(InvalidStatus):
        async with connect(f"ws://{await start_server()}/live", origin="https://evil.test"):  # type: ignore[arg-type]
            pass


BAD: list[str | bytes] = [
    "not json",
    "[]",
    '{"type":"answer"}',
    b"\xff\x00",
    answer("m0", "null \x00 character"),
    answer("m0", "broken \ud800 character"),
    answer("m0", "x" * 20_001),
]


@pytest.mark.parametrize("bad", BAD)
async def test_a_bad_message_gets_an_error_and_the_line_stays_open(
    start_server: StartServer, sessions: Sessions, bad: str | bytes
) -> None:
    _, key = await interview(sessions)
    async with connect(f"ws://{await start_server()}/live") as ws:
        await hello(ws, key)
        await ws.send(bad)
        assert (await until(ws, "error"))["code"] == "bad_message"
        await ws.send(answer("m1"))
        assert (await until(ws, "saved"))["seq"] == 1


async def test_a_refused_answer_says_why(start_server: StartServer, sessions: Sessions) -> None:
    _, key = await interview(sessions)
    async with connect(f"ws://{await start_server()}/live") as ws:
        await hello(ws, key)
        await ws.send(answer("m1", "One"))
        await until(ws, "saved")
        await ws.send(answer("m1", "Two"))
        assert await until(ws, "error") == {
            "type": "error",
            "code": "message_id_reused",
            "message_id": "m1",
        }


async def test_a_server_without_its_tables_is_not_ready(settings: Settings) -> None:
    empty = settings.model_copy(
        update={"database_url": settings.database_url.replace("/pevok_test", "/postgres")}
    )
    transport = httpx.ASGITransport(create_app(empty))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        assert (await http.get("/health/ready")).status_code == 503
