"""The AI this company chose: who is asked first, who takes over, and when to stop."""

import logging
import time
from collections.abc import Sequence
from functools import lru_cache

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.ai.use import Meter, count, used
from pevok.core.config import OwnAISettings, Settings
from pevok.db.engine import Sessions
from pevok.interviews.company import Choices, choices
from pevok.interviews.conductor import PlanQuestion
from pevok.interviews.follow_up import Exchange, ModelFollowUps, Suggestion
from pevok.providers.backup import Rest, first_good
from pevok.providers.chat import (
    PROVIDERS,
    OwnAI,
    cloud_elsewhere,
    company_of,
    is_ready,
    open_for_short_replies,
)
from pevok.providers.trouble import Trouble, trouble

log = logging.getLogger(__name__)

FOLLOW_UP = "follow_up"
TEST = "test"

EXAMPLE = PlanQuestion(
    id="example",
    text="Tell me about a bug that was hard to find.",
    looking_for="Explains how they found the cause, step by step",
    seconds=120,
)
EXAMPLE_ANSWER = [Exchange(EXAMPLE.text, "The app was slow. I looked around and fixed it.")]
"""Made up. The Test button never uses a real candidate's words."""


class LimitReached(Exception):
    """The company's limit for this month is used up."""


class ProviderView(BaseModel):
    id: str
    name: str
    setting: str | None
    """What to set on the server. The value itself never leaves it."""
    ready: bool


class AiTestResult(BaseModel):
    ok: bool
    trouble: Trouble | None = None
    seconds: float


def own_ai(settings: OwnAISettings) -> OwnAI | None:
    if settings.own_ai_url is None:
        return None
    key = settings.own_ai_key
    return OwnAI(settings.own_ai_url, key.get_secret_value() if key else "")


def open_follow_ups(model: str, own: OwnAI | None) -> ModelFollowUps:
    return ModelFollowUps(open_for_short_replies(model, Suggestion, own))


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

    def providers(self) -> list[ProviderView]:
        return [
            ProviderView(id=id_, name=p.name, setting=p.setting, ready=is_ready(id_, self._own))
            for id_, p in PROVIDERS.items()
        ]

    def why_not(self, model: str) -> str | None:
        """Why this server cannot use it, as a code for the page. None if it can."""
        if cloud_elsewhere(model):
            return "ollama_elsewhere"
        return None if is_ready(model.partition(":")[0], self._own) else "no_ai_key"

    def companies(self, chosen: Choices) -> list[str]:
        """Who may receive a candidate's answers. They agree to all of them by name."""
        return list(dict.fromkeys(company_of(m, self._own) for m in chosen.models))

    async def suggest(
        self, question: PlanQuestion, exchange: list[Exchange], agreed: Sequence[str]
    ) -> str | None:
        """A follow-up from the chosen AI, but only from companies the candidate agreed to."""
        async with self._sessions() as db:
            chosen = await choices(db, self._settings)
            models = [m for m in chosen.models if company_of(m, self._own) in agreed]
            if not models or await _limit_reached(db, chosen):
                return None

        async def ask(model: str) -> str | None:
            return await self._ask(FOLLOW_UP, model, question, exchange)

        return await first_good(models, ask, self._rest)

    async def check(self, model: str) -> AiTestResult:
        """Asks for one real follow-up, so a good result means interviews will work too."""
        async with self._sessions() as db:
            if await _limit_reached(db, await choices(db, self._settings)):
                raise LimitReached
        start = time.monotonic()
        wrong = None
        try:
            await self._ask(TEST, model, EXAMPLE, EXAMPLE_ANSWER)
            self._rest.worked(model)
        except Exception as error:
            wrong = trouble(error)
        seconds = round(time.monotonic() - start, 1)
        return AiTestResult(ok=wrong is None, trouble=wrong, seconds=seconds)

    async def _ask(
        self, job: str, model: str, question: PlanQuestion, exchange: list[Exchange]
    ) -> str | None:
        meter = Meter()
        try:
            return await _open(model, self._own).suggest(question, exchange, [meter])
        except Exception as error:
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
