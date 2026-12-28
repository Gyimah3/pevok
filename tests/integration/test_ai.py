"""The AI a company chose: who is asked, who takes over, and what it uses."""

import asyncio
from collections.abc import Iterator
from datetime import date

import pytest
from pydantic import SecretStr

from pevok.ai.chosen import ChosenAI
from pevok.ai.use import Meter, count, used
from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.interviews.company import Choices, choose
from pevok.interviews.conductor import PlanQuestion
from pevok.interviews.follow_up import Exchange
from pevok.providers.chat import PROVIDERS
from tests.integration.conftest import StartServer
from tests.integration.fake_ai import FakeAI, fake_ai
from tests.integration.test_accounts_api import browser
from tests.integration.test_company_settings import put
from tests.integration.test_employer_api import employer

QUESTION = PlanQuestion(id="a", text="Tell me.", looking_for="proof", seconds=60)
SAID = [Exchange("Tell me.", "I fixed it.")]
OWN = "own:127.0.0.1"


@pytest.fixture
def ai(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeAI]:
    """One server that plays two companies: the own server, and OpenAI."""
    with fake_ai() as server:
        settings.own_ai_url = server.url
        settings.own_ai_key = SecretStr("own-value")
        monkeypatch.setenv("OPENAI_API_KEY", "openai-value")
        openai = PROVIDERS["openai"]._replace(url=server.url)
        monkeypatch.setitem(PROVIDERS, "openai", openai)
        yield server


async def pick(sessions: Sessions, **chosen: object) -> None:
    async with sessions.begin() as db:
        await choose(db, Choices.model_validate(chosen), "boss@example.com")


async def test_a_companys_own_server_writes_the_follow_up(
    ai: FakeAI, sessions: Sessions, settings: Settings
) -> None:
    await pick(sessions, model="own:good")
    assert await ChosenAI(sessions, settings).suggest(QUESTION, SAID, [OWN]) == "Why?"
    assert ai.asked == [("good", "own-value")]
    assert "I fixed it." in ai.bodies[0]


async def test_answers_only_go_to_companies_the_candidate_agreed_to(
    ai: FakeAI, sessions: Sessions, settings: Settings
) -> None:
    chosen = ChosenAI(sessions, settings)
    await pick(sessions, model="own:wrong-key", backup="openai:good")
    # They never heard of OpenAI, so it must not help out.
    with pytest.raises(Exception, match="401"):
        await chosen.suggest(QUESTION, SAID, [OWN])
    assert ai.asked == [("wrong-key", "own-value")]
    ai.asked.clear()
    assert await chosen.suggest(QUESTION, SAID, []) is None
    assert await chosen.suggest(QUESTION, SAID, ["own:elsewhere.example.com"]) is None
    assert ai.asked == []
    assert await chosen.suggest(QUESTION, SAID, [OWN, "openai"]) == "Why?"
    assert ai.asked == [("wrong-key", "own-value"), ("good", "openai-value")]
    ai.asked.clear()
    # The main one is new to them, but they did agree to the backup.
    assert await chosen.suggest(QUESTION, SAID, ["openai"]) == "Why?"
    assert ai.asked == [("good", "openai-value")]


async def test_no_ai_means_no_follow_up(ai: FakeAI, sessions: Sessions, settings: Settings) -> None:
    await pick(sessions, model=None, backup="openai:good")
    assert await ChosenAI(sessions, settings).suggest(QUESTION, SAID, ["openai"]) is None
    assert ai.asked == []


async def test_the_monthly_limit_stops_the_ai_but_not_the_interview(
    ai: FakeAI, sessions: Sessions, settings: Settings
) -> None:
    chosen = ChosenAI(sessions, settings)
    await pick(sessions, model="own:good", month_tokens=1000)
    for _ in range(9):
        assert await chosen.suggest(QUESTION, SAID, [OWN]) == "Why?"
    assert await chosen.suggest(QUESTION, SAID, [OWN]) is None
    assert len(ai.asked) == 9
    async with sessions() as db:
        assert tuple(await used(db)) == (9, 1080)
        assert tuple(await used(db, date(2020, 1, 31))) == (0, 0)


async def test_use_is_guessed_when_the_server_does_not_say(
    ai: FakeAI, sessions: Sessions, settings: Settings
) -> None:
    """Otherwise the limit would never be reached."""
    await pick(sessions, model="own:counts-nothing")
    await ChosenAI(sessions, settings).suggest(QUESTION, SAID, [OWN])
    async with sessions() as db:
        requests, tokens = await used(db)
    assert requests == 1
    assert 100 < tokens < 1000


async def test_many_at_once_are_all_counted(sessions: Sessions) -> None:
    async def one() -> None:
        meter = Meter()
        meter.requests, meter.tokens_in, meter.tokens_out = 1, 10, 5
        async with sessions.begin() as db:
            await count(db, "follow_up", "own:x", meter)

    await asyncio.gather(*(one() for _ in range(20)))
    async with sessions() as db:
        assert tuple(await used(db)) == (20, 300)


async def test_the_test_button(
    ai: FakeAI,
    sessions: Sessions,
    start_server: StartServer,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:

        async def check(model: str) -> dict[str, object]:
            found: dict[str, object] = (await boss.post("/settings/ai-test", model=model)).json()
            return found

        good = await check("own:good")
        assert (good["ok"], good["trouble"]) == (True, None)
        assert (await boss.get("/settings"))["model"] is None, "Testing must not choose it"
        for model, trouble in (
            ("own:wrong-key", "key"),
            ("own:no-credit", "money"),
            ("own:bad-words", "format"),
        ):
            bad = await check(model)
            assert (bad["ok"], bad["trouble"]) == (False, trouble)
            assert "own-value" not in str(bad) + caplog.text
        now = await boss.get("/settings")
        assert now["used"]["requests"] == 4
        await put(boss, month_tokens=1000)
        async with sessions.begin() as db:
            meter = Meter()
            meter.tokens_in = 1000
            await count(db, "follow_up", "own:good", meter)
        over = await boss.http.post("/api/employer/settings/ai-test", json={"model": "own:good"})
        assert (over.status_code, over.json()["detail"]) == (409, "ai_limit")
        none = await boss.http.post("/api/employer/settings/ai-test", json={"model": "nobody:x"})
        assert (none.status_code, none.json()["detail"]) == (409, "no_ai_key")
        monkeypatch.setenv("OLLAMA_HOST", "http://192.168.1.20:11434")
        cloud = "ollama:kimi-k3:cloud"
        tested = await boss.http.post("/api/employer/settings/ai-test", json={"model": cloud})
        saved = await boss.http.put("/api/employer/settings", json={"backup": cloud})
        for refused in (tested, saved):
            assert (refused.status_code, refused.json()["detail"]) == (409, "ollama_elsewhere")


async def test_candidates_agree_to_the_backup_too(
    ai: FakeAI, sessions: Sessions, start_server: StartServer
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        wrong = await boss.http.put("/api/employer/settings", json={"backup": "nobody:x"})
        assert wrong.json()["detail"] == "no_ai_key"
        await put(boss, model="own:good", backup="openai:good")
        _, key = await boss.invite(await boss.template())
        async with browser(host, key) as sam:
            assert (await sam.info())["ai"] == [OWN, "openai"]
            await sam.post("/agree", ai=[OWN, "openai"])
            await put(boss, backup="own:other")  # The same company, so it is named once.
            assert (await sam.info())["ai"] == [OWN, "openai"]
        _, key = await boss.invite(await boss.template(), "kim@example.com")
        async with browser(host, key) as kim:
            assert (await kim.info())["ai"] == [OWN]


@pytest.mark.parametrize(("sent", "agreed"), [("openai", ["openai"]), (None, [])])
async def test_a_page_opened_before_an_upgrade_can_still_agree(
    sent: str | None, agreed: list[str], sessions: Sessions, start_server: StartServer
) -> None:
    """The older page knew one AI, or none, and showed the candidate exactly that."""
    host = await start_server()
    async with employer(host, sessions) as boss:
        _, key = await boss.invite(await boss.template())
        async with browser(host, key) as sam:
            await sam.post("/agree", ai=sent)
            now = await sam.info()
            assert (now["agreed"], now["ai"]) == (True, agreed)


async def test_key_changes_reach_a_running_worker(
    ai, sessions, settings, start_server, monkeypatch, caplog
):
    from sqlalchemy import select

    from pevok.accounts.authenticator import secret_for
    from pevok.db.tables import Account
    from pevok.providers import catalog
    from tests.integration.test_accounts_api import code_now

    monkeypatch.delenv("OPENAI_API_KEY")
    worker = ChosenAI(sessions, settings)

    async def listed(provider, key, own):
        assert provider == "openai" and key == "test-private-value"
        return catalog.Catalog(models=["good"])

    monkeypatch.setattr(catalog, "discover", listed)
    async with employer(await start_server(), sessions) as boss:
        path = "/settings/ai-key"

        async def fresh():
            async with sessions.begin() as db:
                account = await db.scalar(select(Account))
                account.last_code_step = 0
                return code_now(secret_for(settings.secret_key, account.authenticator_salt))

        body = {"provider": "openai", "key": "test-private-value"}
        assert (await boss.post(path, code="wrong", **body)).status_code == 403
        code = await fresh()
        result = await boss.post(path, code=code, **body)
        assert result.is_success, result.text
        assert (await boss.post(path, code=code, **body)).status_code == 403
        from pevok.db.tables import ProviderKey

        async with sessions() as db:
            row = await db.get_one(ProviderKey, "openai")
            assert body["key"] not in row.sealed
        await put(boss, model="openai:good")
        assert await worker.suggest(QUESTION, SAID, ["openai"]) == "Why?"
        assert ai.asked == [("good", body["key"])]
        monkeypatch.setenv("OPENAI_API_KEY", "server-value")
        assert await worker.suggest(QUESTION, SAID, ["openai"]) == "Why?"
        assert ai.asked[-1] == ("good", "server-value")
        monkeypatch.delenv("OPENAI_API_KEY")
        removed = await boss.post(path, provider="openai", code=await fresh(), key=None)
        assert removed.is_success
        assert body["key"] not in result.text + removed.text + caplog.text
        assert (await boss.post("/settings/ai-test", model="openai:good")).status_code == 409


async def test_warm_only_local_agreed_model(sessions, settings, monkeypatch):
    from pevok.providers import catalog

    warmed = []

    async def warm(name):
        warmed.append(name)

    monkeypatch.setattr(catalog, "warm", warm)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    await pick(sessions, model="ollama:example")
    chosen = ChosenAI(sessions, settings)
    await chosen.warm([])
    await chosen.warm(["ollama"])
    await pick(sessions, model="ollama:example:cloud")
    await chosen.warm(["ollama-cloud"])
    assert warmed == ["example"]


async def test_remote_plain_http_cannot_change_key(start_server, sessions):
    async with employer(await start_server(), sessions) as boss:
        reply = await boss.http.post(
            "/api/employer/settings/ai-key",
            headers={"Origin": "http://other.example"},
            json={"provider": "openai", "key": "test-only", "code": "000000"},
        )
        assert reply.json() == {"detail": "https_required"}


async def test_speed_check_never_exceeds_the_limit(sessions, settings, monkeypatch):
    from pevok.ai.chosen import AiTestResult, LimitReached

    chosen = ChosenAI(sessions, settings)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    await pick(sessions, month_tokens=1000)

    async def measure(model, key):
        async with sessions.begin() as db:
            meter = Meter()
            meter.tokens_in = 1000
            await count(db, "test", model, meter)
        return AiTestResult(ok=True, seconds=1)

    monkeypatch.setattr(chosen, "_measure", measure)
    with pytest.raises(LimitReached):
        await chosen.check("ollama:small")


async def test_removed_key_never_reopens_a_cached_connection(ai, sessions, settings, monkeypatch):
    from pevok.providers.trouble import CannotOpen

    chosen = ChosenAI(sessions, settings)
    await pick(sessions, model="openai:good")
    assert await chosen.suggest(QUESTION, SAID, ["openai"]) == "Why?"
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setenv("OPENAI_ADMIN_KEY", "never-use-this")
    with pytest.raises(CannotOpen):
        await chosen.suggest(QUESTION, SAID, ["openai"])
    assert len(ai.asked) == 1


async def test_ollama_download_needs_an_employer_and_an_explicit_post(
    sessions, start_server, monkeypatch
):
    from tests.integration.test_employer_api import visitor
    from tests.local_server import Reply, serve

    seen = []

    def answer(request):
        seen.append(request.path)
        if request.path == "/api/tags":
            return Reply(200, {"models": []})
        return Reply(412, {"error": "upgrade"})

    with serve(answer) as address:
        monkeypatch.setenv("OLLAMA_HOST", address)
        from pevok.providers import catalog

        monkeypatch.setattr(
            catalog,
            "local_capacity",
            lambda: catalog.Catalog(state="empty", suggested=catalog.SUGGESTED),
        )
        host = await start_server()
        async with visitor(host) as guest:
            assert (await guest.post("/settings/ollama/download")).status_code == 403
            assert not seen
        async with employer(host, sessions) as boss:
            found = await boss.get("/settings/models/ollama")
            assert found["state"] == "empty" and seen == ["/api/tags"]
            reply = await boss.post("/settings/ollama/download")
            assert reply.json() == {"error": "upgrade"}
            assert seen == ["/api/tags", "/api/tags", "/api/pull"]


async def test_docker_host_ollama_measures_the_second_answer(sessions, settings, monkeypatch):
    from pevok.ai.chosen import AiTestResult

    monkeypatch.setenv("OLLAMA_HOST", "http://host.docker.internal:11434")
    chosen = ChosenAI(sessions, settings)
    times = iter([10, 4])

    async def measure(model, key):
        return AiTestResult(ok=True, seconds=next(times))

    monkeypatch.setattr(chosen, "_measure", measure)
    result = await chosen.check("ollama:small")
    assert result.warm_seconds == 4 and result.speed == "slow"


async def test_inviting_requires_recent_checks_for_actual_keys_and_models(
    ai, sessions, start_server, monkeypatch
):
    from pevok.ai import chosen

    host = await start_server()
    async with employer(host, sessions) as boss:
        await put(boss, model="openai:good", backup="own:no-credit")
        path = "/templates/" + await boss.template(follow_ups=1)

        async def blocked():
            response = await boss.post(
                path + "/invite", name="Private name", email="private@example.com"
            )
            assert response.status_code == 409
            assert response.json()["detail"] == "check_ai"

        async def test_model(model):
            return (await boss.post("/settings/ai-test", model=model)).json()

        await blocked()
        assert ai.asked == []
        assert (await test_model("openai:good"))["ok"]
        assert (await test_model("own:no-credit"))["trouble"] == "money"
        await blocked()
        assert (await boss.get(path + "/connections"))["pending"] == ["own:no-credit"]
        await put(boss, backup="own:good")
        await blocked()
        assert (await test_model("own:good"))["ok"]
        assert not (await boss.get(path + "/connections"))["pending"]
        await boss.invite(path.split("/")[-1])
        assert len(ai.asked) == 3
        assert all(
            "Private name" not in body and "private@example.com" not in body for body in ai.bodies
        )
        monkeypatch.setenv("OPENAI_API_KEY", "different")
        await blocked()
        assert (await test_model("openai:good"))["ok"]
        monkeypatch.setattr(chosen, "CHECK_SECONDS", 0)
        await blocked()
        await boss.invite(await boss.template(follow_ups=0))
        assert len(ai.asked) == 4


async def test_recent_check_cannot_bypass_monthly_limit_or_a_later_failure(
    ai, sessions, start_server
):
    host = await start_server()
    async with employer(host, sessions) as boss:
        await put(boss, model="own:good", month_tokens=1000)
        path = "/templates/" + await boss.template(follow_ups=1)
        assert (await boss.post("/settings/ai-test", model="own:good")).json()["ok"]
        async with sessions.begin() as db:
            meter = Meter()
            meter.tokens_in = 1000
            await count(db, "follow_up", "own:good", meter)
        response = await boss.post(path + "/invite", name="Sam", email="sam@example.com")
        assert response.status_code == 409 and response.json()["detail"] == "ai_limit"
        assert len(ai.asked) == 1
        await put(boss, month_tokens=None)
        ai.reply = lambda body, key: (401, {"error": {"message": "revoked"}})
        assert not (await boss.post("/settings/ai-test", model="own:good")).json()["ok"]
        assert (await boss.get(path + "/connections"))["pending"] == ["own:good"]
        assert len(ai.asked) == 1
