"""The AI this company chose: who is asked first, who takes over, and when to stop."""

import logging
import time
from collections.abc import Sequence
from functools import lru_cache
from typing import Any, Protocol

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.ai.credentials import saved, server_key
from pevok.ai.deeper import DeeperTask, Prepared
from pevok.ai.planning import Planned, PlanningTask
from pevok.ai.use import Meter, count, used
from pevok.core.config import OwnAISettings, Settings
from pevok.core.keys import fingerprint
from pevok.db.engine import Sessions
from pevok.interviews.company import Choices, choices
from pevok.interviews.conductor import PlanQuestion
from pevok.interviews.follow_up import Exchange, Focus, LeadDecision, ModelFollowUps, Suggestion
from pevok.interviews.run import Refused
from pevok.interviews.templates import Draft
from pevok.providers import catalog
from pevok.providers.backup import Rest, first_good
from pevok.providers.chat import (
    PROVIDERS,
    OwnAI,
    cloud_elsewhere,
    company_of,
    is_ready,
    open_for_short_replies,
)
from pevok.providers.trouble import CannotOpen, Trouble, trouble

log = logging.getLogger(__name__)

FOLLOW_UP = "follow_up"
TEST = "test"
CHECK_SECONDS = 600

EXAMPLE = Focus(
    id="example",
    text="Tell me about a bug that was hard to find.",
    looking_for="how they found the cause",
    seconds=120,
    points=((1, "how they found the cause"),),
)
EXAMPLE_ANSWER = [Exchange(EXAMPLE.text, "The app was slow. I looked around and fixed it.")]
"""Made up. The Test button never uses a real candidate's words."""


class Task[Reply](Protocol):
    """Something the AI writes for an employer to check."""

    form: type[BaseModel]
    budget: int

    async def run(self, model: Any, meter: Meter) -> Reply: ...


class LimitReached(Exception):
    """The company's limit for this month is used up."""


class ProviderView(BaseModel):
    id: str
    name: str
    setting: str | None
    """What to set on the server. The value itself never leaves it."""
    ready: bool
    source: str = "none"


class Connections(BaseModel):
    models: list[str]
    pending: list[str]
    problem: str | None = None


class AiTestResult(BaseModel):
    ok: bool
    trouble: Trouble | None = None
    seconds: float
    warm_seconds: float | None = None
    speed: str | None = None


def own_ai(settings: OwnAISettings) -> OwnAI | None:
    if settings.own_ai_url is None:
        return None
    key = settings.own_ai_key
    return OwnAI(settings.own_ai_url, key.get_secret_value() if key else "")


def open_follow_ups(model: str, own: OwnAI | None, key: str = "") -> ModelFollowUps:
    return ModelFollowUps(open_for_short_replies(model, Suggestion, own, key))


def open_lead(model: str, own: OwnAI | None, key: str = "") -> ModelFollowUps:
    return ModelFollowUps(open_for_short_replies(model, LeadDecision, own, key, budget=450))


_lead = lru_cache(maxsize=8)(open_lead)
_open = lru_cache(maxsize=8)(open_follow_ups)


async def _limit_reached(db: AsyncSession, chosen: Choices) -> bool:
    """Requests already on their way still finish, so a month can end slightly over."""
    if chosen.month_tokens is None:
        return False
    return (await used(db)).tokens >= chosen.month_tokens


class ChosenAI:
    def __init__(self, sessions: Sessions, settings: Settings) -> None:
        self._sessions = sessions
        self._settings = settings
        self._own = own_ai(settings)
        self._rest = Rest()
        # A restart or a different server requires a fresh test.
        self._verified: dict[str, tuple[str, float]] = {}

    def _credential(self, model: str, keys: dict[str, str]) -> str:
        provider = model.partition(":")[0]
        return server_key(self._settings, provider) or keys.get(provider, "")

    async def connections(self, db: AsyncSession, chosen: Choices, draft: Draft) -> Connections:
        """Checking readiness never makes a billable request."""
        automatic = draft.preparation is not None and draft.preparation.mode == "run"
        if not draft.follow_ups or not chosen.models:
            missing = automatic and draft.follow_ups and not chosen.models
            return Connections(models=[], pending=[], problem="model_changed" if missing else None)
        keys = await saved(db, self._settings)
        result = Connections(models=chosen.models, pending=[])
        if await _limit_reached(db, chosen):
            result.problem = "ai_limit"
        for model in chosen.models:
            if why := self.why_not(model, keys):
                result.problem = why
            tested = self._verified.get(model)
            if (
                not tested
                or time.monotonic() - tested[1] >= CHECK_SECONDS
                or tested[0] != fingerprint(self._credential(model, keys))
            ):
                result.pending.append(model)
        return result

    def providers(self, keys: dict[str, str]) -> list[ProviderView]:
        return [
            ProviderView(
                id=id_,
                name=p.name,
                setting=p.setting,
                ready=is_ready(id_, self._own) or id_ in keys,
                source="server"
                if server_key(self._settings, id_)
                else "saved"
                if id_ in keys
                else "none",
            )
            for id_, p in PROVIDERS.items()
        ]

    def why_not(self, model: str, keys: dict[str, str]) -> str | None:
        """Why this server cannot use it, as a code for the page. None if it can."""
        if cloud_elsewhere(model):
            return "ollama_elsewhere"
        return (
            None
            if model.partition(":")[0] in keys or is_ready(model.partition(":")[0], self._own)
            else "no_ai_key"
        )

    def companies(self, chosen: Choices) -> list[str]:
        """Who may receive a candidate's answers. They agree to all of them by name."""
        return list(dict.fromkeys(company_of(m, self._own) for m in chosen.models))

    def _on_host(self, model: str) -> bool:
        return model.startswith("ollama:") and company_of(model, self._own) in (
            "ollama",
            "own:host.docker.internal",
        )

    async def warm(self, agreed: Sequence[str]) -> None:
        async with self._sessions() as db:
            chosen = await choices(db, self._settings)
        if (
            chosen.model
            and self._on_host(chosen.model)
            and company_of(chosen.model, self._own) in agreed
        ):
            await catalog.warm(chosen.model.partition(":")[2])

    async def suggest(
        self, question: PlanQuestion, exchange: list[Exchange], agreed: Sequence[str]
    ) -> LeadDecision | str | None:
        """A follow-up from the chosen AI, but only from companies the candidate agreed to."""
        async with self._sessions() as db:
            chosen = await choices(db, self._settings)
            models = [m for m in chosen.models if company_of(m, self._own) in agreed]
            if not models or await _limit_reached(db, chosen):
                return None

        async def ask(model: str) -> LeadDecision | str | None:
            return await self._ask(FOLLOW_UP, model, question, exchange)

        return await first_good(models, ask, self._rest)

    async def plan(
        self,
        draft: Draft,
        expected: str,
        rewrite: int | None,
        guidance: str | None = None,
        add: bool = False,
    ) -> Planned:
        """A rewrite costs one request."""
        return await self._write(PlanningTask(draft, rewrite, guidance, add), expected)

    async def prepare(self, draft: Draft, expected: str) -> Prepared:
        """A deeper question for each thing that matters most. One request."""
        return await self._write(DeeperTask(draft), expected)

    async def _write[Reply](self, task: Task[Reply], expected: str) -> Reply:
        """Only the displayed Main receives the job."""
        async with self._sessions() as db:
            chosen = await choices(db, self._settings)
            if not chosen.model or chosen.model != expected:
                raise Refused("model_changed")
            if await _limit_reached(db, chosen):
                raise Refused("ai_limit")
            keys = await saved(db, self._settings)
        if reason := self.why_not(expected, keys):
            raise Refused(reason)
        provider = expected.partition(":")[0]
        key = server_key(self._settings, provider) or keys.get(provider, "")
        meter = Meter()
        try:
            model = open_for_short_replies(expected, task.form, self._own, key, budget=task.budget)
            return await task.run(model, meter)
        except Refused:
            raise
        except Exception as error:
            self._verified.pop(expected, None)
            raise Refused(f"ai_{trouble(error).value}") from None
        finally:
            await self._count("planning", expected, meter)

    async def check(self, model: str, key: str = "") -> AiTestResult:
        """Asks for one real follow-up, so a good result means interviews will work too."""
        self._verified.pop(model, None)
        if not key:
            async with self._sessions() as db:
                key = self._credential(model, await saved(db, self._settings))
        await self._check_limit()
        first = await self._measure(model, key)
        if first.ok and self._on_host(model):
            await self._check_limit()
            second = await self._measure(model, key)
            if not second.ok:
                return second
            first.warm_seconds = second.seconds
            first.speed = (
                "fast" if second.seconds <= 3 else "slow" if second.seconds <= 8 else "too_slow"
            )
        if first.ok:
            if len(self._verified) >= 64:
                self._verified.pop(next(iter(self._verified)))
            self._verified[model] = fingerprint(key), time.monotonic()
        return first

    async def _check_limit(self) -> None:
        async with self._sessions() as db:
            if await _limit_reached(db, await choices(db, self._settings)):
                raise LimitReached

    async def _measure(self, model: str, key: str) -> AiTestResult:
        start = time.monotonic()
        wrong = None
        try:
            await self._ask(TEST, model, EXAMPLE, EXAMPLE_ANSWER, key)
            self._rest.worked(model)
        except Exception as error:
            wrong = trouble(error)
        seconds = round(time.monotonic() - start, 1)
        return AiTestResult(ok=wrong is None, trouble=wrong, seconds=seconds)

    async def _ask(
        self, job: str, model: str, question: PlanQuestion, exchange: list[Exchange], key: str = ""
    ) -> LeadDecision | str | None:
        meter = Meter()
        try:
            provider = model.partition(":")[0]
            key = key or server_key(self._settings, provider)
            if not key and provider != "ollama":
                async with self._sessions() as db:
                    key = (await saved(db, self._settings)).get(provider, "")
                if not key and provider != "own":
                    raise CannotOpen("The provider key is missing")
            if isinstance(question, Focus):
                return await _lead(model, self._own, key).decide(question, exchange, [meter])
            return await _open(model, self._own, key).suggest(question, exchange, [meter])
        except Exception as error:
            self._verified.pop(model, None)
            log.warning("AI %s failed: %s", model, trouble(error))
            raise
        finally:
            await self._count(job, model, meter)

    async def _count(self, job: str, model: str, meter: Meter) -> None:
        if not meter.requests:
            return
        try:
            async with self._sessions.begin() as db:
                await count(db, job, model, meter)
        except (SQLAlchemyError, OSError) as error:
            # A good follow-up is worth more than an exact count.
            log.error("Could not count AI use: %s", type(error).__name__)
