"""The company's logo, and who sees it."""

import httpx

from pevok.core.picture import LARGEST
from pevok.db.engine import Sessions
from tests.integration.conftest import StartServer
from tests.integration.test_accounts_api import browser
from tests.integration.test_company_settings import put
from tests.integration.test_employer_api import employer
from tests.integration.test_privacy import actions
from tests.pictures import png

URL = "/api/employer/logo"


async def test_a_candidate_sees_the_logo_of_the_company_named_in_the_interview(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        me = await boss.get("")
        assert (me["company"], me["logo"]) == ("", None)
        _, key = await boss.invite(await boss.template())
        async with browser(host, key) as sam:
            name = (await sam.info())["company"]
            assert (await sam.info())["logo"] is None

            sent = await boss.http.put(URL, content=png(40, 20))
            assert sent.status_code == 200, sent.text
            # The interview may be for another company, whose logo this is not.
            await put(boss, company="Someone else")
            assert (await sam.info())["logo"] is None

            await put(boss, company=name.upper())
            address = (await sam.info())["logo"]
            me = await boss.get("")
            assert (me["company"], me["logo"]) == (name.upper(), address)
            assert (await boss.get("/settings"))["logo"] == address

        async with httpx.AsyncClient(base_url=f"http://{host}") as anyone:
            seen = await anyone.get(address)
            assert seen.content == png(40, 20)
            assert seen.headers["Content-Type"] == "image/png"
            assert "immutable" in seen.headers["Cache-Control"]
            assert seen.headers["X-Content-Type-Options"] == "nosniff"
            assert (await anyone.get("/logo/not-this-one")).status_code == 404

        # A new picture has a new address, so no browser keeps showing the old one.
        await boss.http.put(URL, content=png(40, 20, red=10))
        assert (await boss.get(""))["logo"] != address
        assert (await boss.http.delete(URL)).status_code == 200
        assert (await boss.get(""))["logo"] is None
        assert (await actions(boss)).count("settings_changed") >= 3


async def test_only_a_signed_in_employer_can_send_a_small_png(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with httpx.AsyncClient(base_url=f"http://{host}") as anyone:
        outside = await anyone.put(URL, content=png(4, 4), headers={"X-Pevok": "1"})
        assert outside.status_code in (401, 403)
    async with employer(host, sessions) as boss:
        for wrong in (b"", b"<svg/>", b"x" * (LARGEST + 1)):
            reply = await boss.http.put(URL, content=wrong)
            assert (reply.status_code, reply.json()["detail"]) == (422, "not_a_picture")
        assert (await boss.get(""))["logo"] is None
