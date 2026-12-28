import asyncio
import base64
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select, update
from websockets.asyncio.client import connect

from pevok.accounts.accounts import remove_account
from pevok.accounts.authenticator import code_at
from pevok.db.engine import Sessions
from pevok.db.query import Query
from pevok.db.tables import Account, BackupCode, Session
from pevok.interviews.access import new_interview
from tests.integration.conftest import StartServer
from tests.integration.helpers import EMAIL, plan
from tests.integration.test_live import close_code, hello

PASSWORD = "four quiet green boats"


class Browser:
    def __init__(self, http: httpx.AsyncClient, key: str) -> None:
        self.http, self.key = http, key

    async def post(self, path: str, **body: Any) -> httpx.Response:
        return await self.http.post(f"/api/candidate{path}", json=body)

    async def info(self) -> dict[str, Any]:
        found: dict[str, Any] = (await self.http.get("/api/candidate")).json()
        return found

    async def secret(self) -> bytes:
        shown = (await self.http.get("/api/candidate/account/authenticator")).json()
        return base64.b32decode(shown["key"].replace(" ", ""))

    async def sign_up(self) -> tuple[bytes, list[str]]:
        await self.post("/agree")
        assert (await self.post("/account", password=PASSWORD)).status_code == 200
        secret = await self.secret()
        done = await self.post("/account/authenticator", code=code_now(secret))
        assert done.status_code == 200
        await self.post("/account/codes/saved")
        return secret, done.json()["codes"]


def code_now(secret: bytes, later: int = 0) -> str:
    return code_at(secret, int(time.time()) // 30 + later)


async def invited(sessions: Sessions, email: str = EMAIL) -> str:
    async with sessions.begin() as db:
        return (await new_interview(db, plan(), timedelta(hours=1), email))[1]


@asynccontextmanager
async def browser(host: str, key: str) -> AsyncIterator[Browser]:
    headers = {"Authorization": f"Bearer {key}"}
    async with httpx.AsyncClient(base_url=f"http://{host}", headers=headers) as http:
        yield Browser(http, key)


async def test_the_whole_sign_up(start_server: StartServer, sessions: Sessions) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam:
        early = await sam.post("/account", password=PASSWORD)
        assert (early.status_code, early.json()["detail"]) == (409, "agree_first")
        await sam.post("/agree")
        weak = await sam.post("/account", password="password")
        assert weak.json()["detail"] == "weak_password"
        assert (await sam.info())["account"] == "none"

        made = await sam.post("/account", password=PASSWORD)
        cookie = made.headers["set-cookie"]
        assert "HttpOnly" in cookie and "samesite=strict" in cookie.lower()
        assert (made.json()["account"], made.json()["signed_in"]) == ("authenticator", True)

        shown = (await sam.http.get("/api/candidate/account/authenticator")).json()
        assert shown["picture"].startswith("data:image/svg+xml")
        wrong = await sam.post("/account/authenticator", code="000000")
        assert wrong.json()["detail"] == "wrong_code"
        done = await sam.post("/account/authenticator", code=code_now(await sam.secret()))
        assert len(set(done.json()["codes"])) == 8
        assert (await sam.info())["account"] == "codes"
        assert (await sam.post("/account/codes/saved")).json()["account"] == "ready"
        assert (await sam.post("/account/codes")).status_code == 409
        assert (await sam.http.get("/api/candidate/account/authenticator")).status_code == 409


async def test_codes_can_be_made_again_only_until_they_are_saved(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam:
        await sam.post("/agree")
        await sam.post("/account", password=PASSWORD)
        first = await sam.post("/account/authenticator", code=code_now(await sam.secret()))
        again = await sam.post("/account/codes")
        assert not set(first.json()["codes"]) & set(again.json()["codes"])
    async with sessions() as db:
        assert await Query(BackupCode).count(db) == 8


async def test_the_interview_opens_only_for_a_finished_account(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, key = await start_server(), await invited(sessions)

    async def refused(cookies: httpx.Cookies) -> bool:
        header = {"Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items())}
        async with connect(f"ws://{host}/live", additional_headers=header) as ws:
            await ws.send(f'{{"type":"hello","key":"{key}","after":0}}')
            try:
                return await close_code(ws) == 4403
            except TimeoutError:
                return False

    async with browser(host, key) as sam:
        assert await refused(sam.http.cookies)
        await sam.post("/agree")
        await sam.post("/account", password=PASSWORD)
        assert await refused(sam.http.cookies)
        await sam.post("/account/authenticator", code=code_now(await sam.secret()))
        await sam.post("/account/codes/saved")
        header = {"Cookie": f"pevok_session={sam.http.cookies['pevok_session']}"}
        async with connect(f"ws://{host}/live", additional_headers=header) as ws:
            assert (await hello(ws, key))["type"] == "ready"


async def test_another_persons_account_does_not_open_it(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    mine, theirs = await invited(sessions), await invited(sessions, "kim@example.com")
    async with browser(host, mine) as sam:
        await sam.sign_up()
        sam.http.headers["Authorization"] = f"Bearer {theirs}"
        info = await sam.info()
        assert (info["account"], info["signed_in"]) == ("none", False)
        header = {"Cookie": f"pevok_session={sam.http.cookies['pevok_session']}"}
        async with connect(f"ws://{host}/live", additional_headers=header) as ws:
            await ws.send(f'{{"type":"hello","key":"{theirs}","after":0}}')
            assert await close_code(ws) == 4403


async def test_signing_in_on_another_device(start_server: StartServer, sessions: Sessions) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam:
        secret, codes = await sam.sign_up()
    async with browser(host, key) as phone:
        assert (await phone.info())["signed_in"] is False
        again = await phone.post("/account", password="another long password")
        assert again.json()["detail"] == "account_exists"
        only = await phone.post("/account/sign-in", password=PASSWORD)
        assert (only.status_code, only.json()["detail"]) == (403, "wrong_sign_in")
        code = code_now(secret, later=1)
        good = await phone.post("/account/sign-in", password=PASSWORD, code=code)
        assert good.json()["signed_in"] is True
        await phone.post("/account/sign-out")
        assert (await phone.info())["signed_in"] is False
        used = await phone.post("/account/sign-in", password=PASSWORD, code=code)
        assert used.status_code == 403

        typed = codes[0].lower().replace("-", " ")
        assert (
            await phone.post("/account/sign-in", password=PASSWORD, backup_code=typed)
        ).status_code == 200
        assert (
            await phone.post("/account/sign-in", password=PASSWORD, backup_code=typed)
        ).status_code == 403


async def test_guessing_is_stopped(start_server: StartServer, sessions: Sessions) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam:
        secret, _ = await sam.sign_up()
        tries = [sam.post("/account/sign-in", password=f"wrong guess {n}") for n in range(8)]
        statuses = sorted(r.status_code for r in await asyncio.gather(*tries))
        assert statuses == [403] * 5 + [429] * 3
        code = code_now(secret, later=1)
        locked = await sam.post("/account/sign-in", password=PASSWORD, code=code)
        assert locked.status_code == 429 and int(locked.headers["retry-after"]) > 0
        async with sessions.begin() as db:
            await db.execute(update(Account).values(locked_until=datetime.now(UTC)))
        open_again = await sam.post("/account/sign-in", password=PASSWORD, code=code)
        assert open_again.status_code == 200


async def test_guessing_the_first_code_is_stopped(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam:
        await sam.post("/agree")
        await sam.post("/account", password=PASSWORD)
        replies = [await sam.post("/account/authenticator", code="000000") for _ in range(6)]
        assert [r.status_code for r in replies] == [403] * 5 + [429]


async def test_two_sign_ups_at_once_make_one_account(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam, browser(host, key) as other:
        await sam.post("/agree")
        replies = await asyncio.gather(
            sam.post("/account", password=PASSWORD), other.post("/account", password=PASSWORD)
        )
        assert sorted(r.status_code for r in replies) == [200, 409]


async def test_an_old_session_ends(start_server: StartServer, sessions: Sessions) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam:
        await sam.sign_up()
        async with sessions.begin() as db:
            await db.execute(update(Session).values(expires_at=datetime.now(UTC)))
        assert (await sam.info())["signed_in"] is False


async def test_nothing_secret_is_in_the_database(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam:
        secret, codes = await sam.sign_up()
        token = sam.http.cookies["pevok_session"]
    async with sessions() as db:
        account = (await db.scalars(select(Account))).one()
        kept = [str(vars(account))]
        kept += list(await db.scalars(select(BackupCode.fingerprint)))
        kept += list(await db.scalars(select(Session.token_fingerprint)))
    for hidden in (PASSWORD, base64.b32encode(secret).decode(), token, *codes):
        assert hidden not in " ".join(kept)


async def test_a_reset_lets_them_sign_up_again(
    start_server: StartServer, sessions: Sessions
) -> None:
    host, key = await start_server(), await invited(sessions)
    async with browser(host, key) as sam:
        await sam.sign_up()
        async with sessions.begin() as db:
            assert await remove_account(db, "candidate", EMAIL)
            assert not await remove_account(db, "candidate", EMAIL)
        info = await sam.info()
        assert (info["account"], info["signed_in"]) == ("none", False)
        await sam.sign_up()
