"""What the company chooses, and whom each choice reaches."""

from typing import Any

import pytest

from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.interviews.conductor import PlanQuestion
from pevok.interviews.follow_up import Exchange
from tests.integration.conftest import StartServer
from tests.integration.test_accounts_api import browser
from tests.integration.test_employer_api import employer
from tests.integration.test_privacy import actions


async def put(boss: Any, **changes: Any) -> dict[str, Any]:
    reply = await boss.http.put("/api/employer/settings", json=changes)
    assert reply.status_code == 200, reply.text
    found: dict[str, Any] = reply.json()
    return found


async def test_new_interviews_start_with_the_chosen_values(
    start_server: StartServer, sessions: Sessions
) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        first = await boss.get("/settings")
        assert (first["minutes"], first["follow_ups"], first["level"]) == (30, 1, 1)
        await put(boss, company="Northwind", minutes=45)
        now = await put(boss, follow_ups=2, level=2)
        assert (now["company"], now["minutes"], now["follow_ups"]) == ("Northwind", 45, 2)
        draft = (await boss.post("/templates")).json()["draft"]
        assert (draft["company"], draft["minutes"]) == ("Northwind", 45)
        assert (draft["follow_ups"], draft["level"]) == (2, 2)
        assert "settings_changed" in await actions(boss)
        for wrong in ({"minutes": 1}, {"keep_days": 0}, {"model": "no-provider"}, {"other": 1}):
            reply = await boss.http.put("/api/employer/settings", json=wrong)
            assert reply.status_code == 422, wrong


async def test_deleting_after_reaches_new_invitations_only(
    start_server: StartServer, sessions: Sessions, settings: Settings
) -> None:
    settings.keep_days = 10
    host = await start_server()
    async with employer(host, sessions) as boss:
        assert (await boss.get("/settings"))["keep_days"] == 10
        template = await boss.template()
        _, before = await boss.invite(template)
        await put(boss, keep_days=90)
        _, after = await boss.invite(template, "kim@example.com")
        await put(boss, keep_days=None)
        _, never = await boss.invite(template, "lee@example.com")
        for key, days in ((before, 10), (after, 90), (never, None)):
            async with browser(host, key) as sam:
                assert (await sam.info())["keep_days"] == days


async def test_choosing_an_ai(
    start_server: StartServer, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "made-up-value")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    host = await start_server()
    async with employer(host, sessions) as boss:
        found = await boss.get("/settings")
        ready = {p["id"]: p["ready"] for p in found["providers"]}
        assert (ready["openai"], ready["anthropic"], ready["ollama"]) == (True, False, True)
        assert "made-up-value" not in str(found)
        no_key = await boss.http.put("/api/employer/settings", json={"model": "anthropic:x"})
        assert (no_key.status_code, no_key.json()["detail"]) == (409, "no_ai_key")
        _, key = await boss.invite(await boss.template())
        async with browser(host, key) as sam:
            assert (await sam.info())["ai"] is None
            await put(boss, model="openai:some-model")
            assert (await sam.info())["ai"] == "openai"
            await sam.post("/agree", ai="openai")
            await put(boss, model="ollama:other")
            # They agreed to the first one, so that is still what they see.
            assert (await sam.info())["ai"] == "openai"
        assert (await boss.get(""))["ai"] == "ollama"


async def test_answers_only_go_to_the_ai_a_candidate_agreed_to(
    sessions: Sessions, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pevok.api import ai

    asked: list[str] = []

    class Fake:
        def __init__(self, model: str) -> None:
            self.model = model

        async def suggest(self, *_: Any) -> str:
            asked.append(self.model)
            return "And then?"

    monkeypatch.setattr(ai, "_open", Fake)
    settings.model = "ollama:one"
    chosen = ai.ChosenAI(sessions, settings)
    question = PlanQuestion(id="a", text="?", looking_for="x", seconds=60)
    said = [Exchange("?", "words")]
    assert await chosen.suggest(question, said, "ollama") == "And then?"
    assert await chosen.suggest(question, said, "openai") is None
    assert await chosen.suggest(question, said, None) is None
    settings.model = None
    assert await chosen.suggest(question, said, "ollama") is None
    assert asked == ["ollama:one"]
