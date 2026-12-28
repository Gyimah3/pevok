import json
from datetime import timedelta

import httpx
from websockets.asyncio.client import connect

from pevok.db.engine import Sessions
from pevok.interviews.access import new_interview
from tests.integration.conftest import StartServer
from tests.integration.helpers import COOKIE, EMAIL, plan, sign_in_test_browser
from tests.integration.test_live import hello, until


async def invited(sessions: Sessions) -> str:
    async with sessions.begin() as db:
        await sign_in_test_browser(db)
        return (await new_interview(db, plan(), timedelta(hours=1), EMAIL))[1]


async def test_only_the_key_opens_the_page(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    key = await invited(sessions)
    url = f"http://{host}/api/candidate"
    async with httpx.AsyncClient() as http:
        assert (await http.get(url)).status_code == 401
        assert (await http.get(url, headers={"Authorization": "Bearer no"})).status_code == 401
        good = await http.get(url, headers={"Authorization": f"Bearer {key}"})
    assert good.headers["Cache-Control"] == "no-store"
    assert good.json() == {
        "title": "Engineer",
        "company": "Acme",
        "minutes": 10,
        "questions": 3,
        "checks": ["secret aim 1", "secret aim 2", "secret aim 3"],
        "ai": [],
        "status": "ready",
        "agreed": False,
        "extra_time": False,
        "person_asked": False,
        "email": EMAIL,
        "account": "ready",
        "signed_in": False,
        "decision": None,
        "keep_days": None,
        "logo": None,
        "watch": False,
    }


async def test_nothing_starts_before_the_candidate_agrees(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    key = await invited(sessions)
    async with connect(
        f"ws://{host}/live", additional_headers=COOKIE, origin=f"http://{host}"
    ) as ws:  # type: ignore[arg-type]
        await hello(ws, key)
        await ws.send(json.dumps({"type": "start"}))
        assert (await until(ws, "error"))["code"] == "agree_first"
        async with httpx.AsyncClient(headers={"Authorization": f"Bearer {key}"}) as http:
            url = f"http://{host}/api/candidate"
            done = await http.post(f"{url}/agree", json={"extra_time": True})
            assert done.json()["agreed"]
            await ws.send(json.dumps({"type": "start"}))
            event = await until(ws, "event")
            assert event["data"]["seconds"] == 90
            assert (await http.get(url)).json()["status"] == "started"


async def test_asking_for_a_person(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    key = await invited(sessions)
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {key}"}) as http:
        for _ in range(2):
            reply = await http.post(f"http://{host}/api/candidate/person")
            assert reply.json()["person_asked"]
