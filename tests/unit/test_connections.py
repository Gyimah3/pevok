"""Every AI library sends real requests here, to a server on this computer.

The libraries differ in what they do by themselves: ask again, follow a redirect, read an address
from the environment. Candidates' words may go only where our own code sends them.
"""

import json
from collections.abc import Iterator
from typing import Any

import langsmith
import pytest
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith.utils import get_env_var

from pevok.ai.chosen import open_follow_ups
from pevok.ai.use import Meter
from pevok.interviews.conductor import PlanQuestion
from pevok.interviews.follow_up import Exchange
from pevok.providers.chat import PROVIDERS, OwnAI, open_model
from pevok.providers.trouble import Trouble, trouble
from pevok.scoring.engine import JudgeError
from pevok.scoring.judge import ModelJudge
from pevok.scoring.models import Answer, Question
from tests.local_server import Reply, Request, reply_from, serve

QUESTION = PlanQuestion(id="a", text="Tell me.", looking_for="proof", seconds=60)
WORDS = "I fixed the billing system"
EVERY = tuple(PROVIDERS)
NAMED = tuple(name for name, provider in PROVIDERS.items() if provider.url)


class Server:
    """Gives every request the same reply, and remembers what it was sent."""

    def __init__(self) -> None:
        self.url = ""
        self.reply = Reply(500, {"error": {"message": "Down"}})
        self.asked: list[Request] = []

    def __call__(self, request: Request) -> Reply:
        self.asked.append(request)
        return self.reply


@pytest.fixture
def company(monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    """Plays every AI company, by standing at what our code thinks is its official address."""
    server = Server()
    with serve(server) as server.url:
        for name in NAMED:
            monkeypatch.setitem(PROVIDERS, name, PROVIDERS[name]._replace(url=server.url))
            monkeypatch.setenv(str(PROVIDERS[name].setting), "made-up-value")
        monkeypatch.setenv("OLLAMA_HOST", server.url)
        yield server


@pytest.fixture
def stranger() -> Iterator[Server]:
    server = Server()
    with serve(server) as server.url:
        yield server


async def ask(provider: str, company: Server, meter: Meter | None = None) -> str | None:
    asker = open_follow_ups(f"{provider}:some-model", OwnAI(company.url))
    return await asker.suggest(QUESTION, [Exchange("Tell me.", WORDS)], [meter] if meter else [])


def test_named_companies_have_their_official_address() -> None:
    assert {name: PROVIDERS[name].url for name in EVERY} == {
        "openai": "https://api.openai.com/v1",
        "anthropic": "https://api.anthropic.com",
        "openrouter": "https://openrouter.ai/api/v1",
        "google_genai": "https://generativelanguage.googleapis.com",
        "ollama": None,
        "own": None,
    }


@pytest.mark.parametrize("provider", NAMED)
async def test_the_environment_cannot_send_answers_elsewhere(
    provider: str, company: Server, stranger: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "OPENAI_PROXY",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_API_URL",
        "ANTHROPIC_PROXY",
        "GOOGLE_GEMINI_BASE_URL",
        "GOOGLE_VERTEX_BASE_URL",
        "OPENROUTER_API_BASE",
        "LANGSMITH_GATEWAY",
    ):
        monkeypatch.setenv(name, stranger.url)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    with pytest.raises(Exception, match="Down"):
        await ask(provider, company)
    assert stranger.asked == []
    assert WORDS in company.asked[0].body


@pytest.mark.parametrize("status", [500, 429])
@pytest.mark.parametrize("provider", EVERY)
async def test_a_library_never_asks_again_by_itself(
    provider: str, status: int, company: Server
) -> None:
    """Otherwise the backup comes late, and a provider gets more requests than we allow."""
    company.reply = Reply(status, {"error": {"message": "Later"}})
    with pytest.raises(Exception) as caught:
        await ask(provider, company)
    assert len(company.asked) == 1
    assert trouble(caught.value) is Trouble.BUSY


@pytest.mark.parametrize("provider", EVERY)
async def test_a_redirect_is_not_followed(provider: str, company: Server, stranger: Server) -> None:
    company.reply = Reply(307, {}, go_to=f"{stranger.url}/v1/chat/completions")
    with pytest.raises(Exception) as caught:
        await ask(provider, company)
    assert (len(company.asked), stranger.asked) == (1, [])
    assert trouble(caught.value) is Trouble.UNREACHABLE


async def test_google_follows_no_redirect_when_aiohttp_is_installed(
    company: Server, stranger: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its library prefers aiohttp, which would follow one. We do not install aiohttp, so this
    only makes the library believe that it is there. Using it would then fail in another way."""
    monkeypatch.setattr("google.genai._api_client.has_aiohttp", True)
    company.reply = Reply(307, {}, go_to=stranger.url)
    with pytest.raises(Exception) as caught:
        await ask("google_genai", company)
    assert (len(company.asked), stranger.asked) == (1, [])
    assert trouble(caught.value) is Trouble.UNREACHABLE


async def test_an_own_server_is_not_told_who_you_are_at_openai(
    company: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("OPENAI_API_KEY", "OPENAI_ADMIN_KEY", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID"):
        monkeypatch.setenv(name, "belongs-to-openai")
    with pytest.raises(Exception, match="Down"):
        await ask("own", company)
    assert "belongs-to-openai" not in str(company.asked)


async def test_no_copy_goes_to_langsmith(
    company: Server, stranger: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2"):
        monkeypatch.setenv(name, "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "made-up-value")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", stranger.url)
    get_env_var.cache_clear()
    langsmith.configure(enabled=None)  # As if nothing had opened a model yet.
    try:
        with pytest.raises(Exception, match="Down"):
            await ask("own", company)
        judge = ModelJudge(open_model("own:some-model", OwnAI(company.url)))
        with pytest.raises(JudgeError):
            judge.judge(
                Question(id="a", text="Tell me.", looking_for="proof"),
                Answer(question_id="a", turns=[WORDS]),
            )
        wait_for_all_tracers()
    finally:
        get_env_var.cache_clear()
    assert stranger.asked == []
    assert all(WORDS in request.body for request in company.asked)


async def test_a_local_model_is_kept_quick_and_short(company: Server) -> None:
    """Left alone, a small one thinks for minutes, or writes blank space without end."""
    company.reply = reply_from("ollama", '{"ask": true, "question": "How?"}', (100, 20))
    assert await ask("ollama", company) == "How?"
    sent = json.loads(company.asked[0].body)
    assert (sent["think"], sent["format"]) == (False, "json")
    assert sent["options"]["num_predict"] == 300
    assert sent["options"]["temperature"] == 0.2


@pytest.mark.parametrize("provider", NAMED)
async def test_other_providers_still_get_the_exact_form(provider: str, company: Server) -> None:
    with pytest.raises(Exception, match="Down"):
        await ask(provider, company)
    assert "Whether a follow-up question would help." in company.asked[0].body


@pytest.mark.parametrize("cut", [False, True])
@pytest.mark.parametrize("provider", EVERY)
async def test_a_reply_we_cannot_use_is_counted_too(
    provider: str, cut: bool, company: Server
) -> None:
    """Some libraries raise before they say what was used. The provider still charges for it."""
    company.reply = reply_from(provider, '{"ask": tr', (100, 2000), cut)
    meter = Meter()
    with pytest.raises(Exception) as caught:
        await ask(provider, company, meter)
    assert (meter.requests, meter.tokens_in, meter.tokens_out) == (1, 100, 2000)
    assert trouble(caught.value) is Trouble.FORMAT


@pytest.mark.parametrize("cut", [False, True])
@pytest.mark.parametrize("provider", EVERY)
async def test_a_server_that_says_nothing_was_used_is_not_free(
    provider: str, cut: bool, company: Server
) -> None:
    """Otherwise the limit would never be reached."""
    company.reply = reply_from(provider, "Hm. " * 100, (0, 0), cut)
    meter = Meter()
    with pytest.raises(Exception) as caught:
        await ask(provider, company, meter)
    assert trouble(caught.value) is Trouble.FORMAT
    assert 100 < meter.tokens_in < 1000
    assert 100 <= meter.tokens_out < 200


@pytest.mark.parametrize("provider", EVERY)
async def test_an_empty_reply_is_a_reply_in_the_wrong_form(provider: str, company: Server) -> None:
    company.reply = Reply(200, {})
    with pytest.raises(Exception) as caught:
        await ask(provider, company)
    assert trouble(caught.value) is Trouble.FORMAT


@pytest.mark.parametrize(
    ("status", "said", "expected"),
    [
        (401, "Wrong", Trouble.KEY),
        (402, "Pay first", Trouble.MONEY),
        (403, "Not allowed", Trouble.KEY),
        (403, "It requires moderation and your input was flagged", Trouble.FORMAT),
        (404, "No such model", Trouble.MODEL),
        (400, "a/b is not a valid model ID", Trouble.MODEL),
        (400, "API key not valid. Please pass a valid API key.", Trouble.KEY),
        (400, f"Cannot read '{WORDS}, my api key, insufficient_quota'", Trouble.FORMAT),
        (429, "You exceeded your quota, check your plan and billing details.", Trouble.BUSY),
    ],
)
@pytest.mark.parametrize("provider", EVERY)
async def test_a_servers_errors_are_sorted(
    provider: str, status: int, said: str, expected: Trouble, company: Server
) -> None:
    company.reply = Reply(status, {"error": {"code": status, "message": said}})
    with pytest.raises(Exception) as caught:
        await ask(provider, company)
    assert trouble(caught.value) is expected


@pytest.mark.parametrize("provider", EVERY)
@pytest.mark.parametrize("fault", ["none", "private", "extra", "short", "sentence"])
async def test_planning_contract_across_providers(
    provider: str, company: Server, fault: str
) -> None:
    from pevok.ai.planning import PlanningTask, Proposal
    from pevok.interviews.planning import Preparation
    from pevok.interviews.run import Refused
    from pevok.interviews.templates import Draft
    from pevok.providers.chat import open_for_short_replies

    draft = Draft(
        title="Support",
        company="Hidden Company",
        preparation=Preparation(
            mode="run",
            field="Billing",
            description="Resolve duplicate payments for customers.",
            priorities="Keep accounts safe.",
        ),
    )
    areas = [
        dict(
            area=name,
            why="Needed",
            question=f"How would you handle {name}?",
            evidence=["What they check first", "What they tell the customer"],
        )
        for name in ("billing", "privacy", "disputes")
    ]
    if fault == "private":
        areas[0]["evidence"] = ["Whether you are married", "What they do"]
    if fault == "extra":
        areas[0]["decision"] = "hire"
    if fault == "short":
        areas.pop()
    if fault == "sentence":
        areas[0]["evidence"] = ["Explains steps"]
    result = {"areas": areas}
    structured_reply(company, provider, "Proposal", result)
    meter = Meter()
    task = PlanningTask(draft, None)
    model = open_for_short_replies(
        f"{provider}:some-model", Proposal, OwnAI(company.url), budget=1400
    )
    if fault == "none":
        planned = (await task.run(model, meter)).model_dump()
        for area in areas:
            area["evidence"] = "What they check first\nWhat they tell the customer"
        assert planned == result
    else:
        with pytest.raises((Refused, ValueError)):
            await task.run(model, meter)
    assert len(company.asked) == 1
    body = company.asked[0].body
    assert "Keep accounts safe." in body and "Hidden Company" not in body
    assert (meter.requests, meter.tokens_in, meter.tokens_out) == (1, 100, 120)
    assert "1400" in body


def structured_reply(company: Server, provider: str, form: str, result: dict[str, Any]) -> None:
    company.reply = reply_from(provider, json.dumps(result), (100, 120))
    if provider == "anthropic":
        assert isinstance(company.reply.body, dict)
        company.reply.body.update(
            content=[dict(type="tool_use", id="1", name=form, input=result)],
            stop_reason="tool_use",
        )
    if provider == "openrouter":
        assert isinstance(company.reply.body, dict)
        call = dict(type="function", id="1", function=dict(name=form, arguments=json.dumps(result)))
        company.reply.body["choices"][0].update(
            message=dict(role="assistant", content=None, tool_calls=[call]),
            finish_reason="tool_calls",
        )


@pytest.mark.parametrize("provider", EVERY)
@pytest.mark.parametrize("extra", [False, True])
async def test_one_lead_reply_is_data_only(provider: str, company: Server, extra: bool) -> None:
    from pevok.ai.chosen import open_lead
    from pevok.interviews.follow_up import Focus, LeadDecision

    result: dict[str, Any] = {"points": [{"n": 1, "words": "fixed", "ask": "How did you check?"}]}
    if extra:
        result["verdict"] = "reject"
    structured_reply(company, provider, "LeadDecision", result)
    ai = open_lead(f"{provider}:some-model", OwnAI(company.url))
    meter = Meter()
    focus = Focus(**QUESTION.model_dump(), points=((1, "proof"),))
    call = ai.decide(focus, [Exchange("Tell me.", WORDS)], [meter])
    if extra:
        with pytest.raises(ValueError):
            await call
    else:
        assert await call == LeadDecision.model_validate(result)
    assert len(company.asked) == meter.requests == 1
    assert meter.tokens_in + meter.tokens_out == 220
    assert "400" in company.asked[0].body


@pytest.mark.parametrize(("level", "real"), [(0, False), (1, True), (2, True)])
def test_experienced_people_are_asked_about_real_work(level: int, real: bool) -> None:
    from pevok.ai.planning import messages
    from pevok.interviews.planning import Preparation
    from pevok.interviews.templates import Draft

    told = messages(Draft(level=level), Preparation(mode="run"), None, None)[0].text
    assert ("really did" in told) is real
    assert ("Use only hypothetical scenarios" in told) is not real
