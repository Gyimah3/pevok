"""What an employer can change about their own sign-in."""

import base64

from sqlalchemy import update

from pevok.db.engine import Sessions
from pevok.db.tables import Account
from tests.integration.conftest import StartServer
from tests.integration.test_accounts_api import PASSWORD, code_now
from tests.integration.test_employer_api import BOSS, Employer, employer, visitor

NEW = "seven loud orange trains"


async def codes_of(boss: Employer, sessions: Sessions) -> list[str]:
    """Backup codes prove who it is, since an app code works only once."""
    async with sessions.begin() as db:
        await db.execute(update(Account).values(codes_saved_at=None))
    codes: list[str] = (await boss.post("/account/codes")).json()["codes"]
    await boss.post("/account/codes/saved")
    return codes


async def test_a_name(start_server: StartServer, sessions: Sessions) -> None:
    async with employer(await start_server(), sessions) as boss:
        assert (await boss.get(""))["name"] == ""
        saved = await boss.http.put("/api/employer/account/name", json={"name": " Maya Chen "})
        assert saved.json()["name"] == "Maya Chen"
        assert (await boss.get(""))["name"] == "Maya Chen"


async def test_a_new_password_signs_out_everywhere_else(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss, visitor(host) as phone:
        codes = await codes_of(boss, sessions)
        signed = await phone.post(
            "/account/sign-in", email=BOSS, password=PASSWORD, backup_code=codes[0]
        )
        assert signed.status_code == 200
        change = {"password": PASSWORD, "backup_code": codes[1], "new_password": NEW}
        wrong = await boss.post("/account/password", **{**change, "password": "not it"})
        assert wrong.json()["detail"] == "wrong_sign_in"
        weak = await boss.post("/account/password", **{**change, "new_password": "short"})
        assert weak.json()["detail"] == "weak_password"
        assert (await boss.post("/account/password", **change)).status_code == 200
        assert (await boss.get(""))["signed_in"] is True
        assert (await phone.get(""))["signed_in"] is False
        old = await phone.post(
            "/account/sign-in", email=BOSS, password=PASSWORD, backup_code=codes[2]
        )
        assert old.status_code == 403
        new = await phone.post("/account/sign-in", email=BOSS, password=NEW, backup_code=codes[2])
        assert new.status_code == 200


async def test_devices(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss, visitor(host) as phone:
        codes = await codes_of(boss, sessions)
        phone.http.headers["User-Agent"] = (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0) Version/26.0 Mobile/15E148 Safari/604.1"
        )
        await phone.post("/account/sign-in", email=BOSS, password=PASSWORD, backup_code=codes[0])
        found = await boss.get("/account/security")
        assert found["codes_left"] == 7
        assert [(d["device"], d["here"]) for d in found["devices"]] == [
            ("Safari on iPhone", False),
            ("Unknown browser", True),
        ]
        assert (await boss.post("/account/sign-out-others")).status_code == 200
        assert (await phone.get(""))["signed_in"] is False
        assert len((await boss.get("/account/security"))["devices"]) == 1


async def test_new_backup_codes(start_server: StartServer, sessions: Sessions) -> None:
    async with employer(await start_server(), sessions) as boss:
        codes = await codes_of(boss, sessions)
        refused = await boss.post("/account/codes/new", password=PASSWORD, code="000000")
        assert refused.status_code == 403
        made = await boss.post("/account/codes/new", password=PASSWORD, backup_code=codes[0])
        assert len(set(made.json()["codes"]) - set(codes)) == 8
        assert (await boss.get(""))["account"] == "ready"
        again = await boss.post("/account/codes/new", password=PASSWORD, backup_code=codes[1])
        assert again.status_code == 403, "Old codes end"


async def test_the_old_phone_works_until_the_new_one_does(
    start_server: StartServer, sessions: Sessions
) -> None:
    async with employer(await start_server(), sessions) as boss:
        codes = await codes_of(boss, sessions)
        early = await boss.post("/account/phone/confirm", code="123456")
        assert early.status_code == 409
        shown = await boss.post("/account/phone", password=PASSWORD, backup_code=codes[0])
        secret = base64.b32decode(shown.json()["key"])
        wrong = await boss.post("/account/phone/confirm", code="000000")
        assert wrong.json()["detail"] == "wrong_code"
        # Nothing changed yet, so the old backup codes still work.
        assert (await boss.get("/account/security"))["codes_left"] == 7
        done = await boss.post("/account/phone/confirm", code=code_now(secret))
        assert len(done.json()["codes"]) == 8
        await boss.post("/account/sign-out")
        signed = await boss.post(
            "/account/sign-in", email=BOSS, password=PASSWORD, code=code_now(secret, 1)
        )
        assert signed.status_code == 200
