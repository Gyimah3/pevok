"""Which AI writes the follow-ups right now, and which ones this server could use."""

import os
from functools import lru_cache
from importlib.util import find_spec

from pydantic import BaseModel

from pevok.core.config import Settings
from pevok.db.engine import Sessions
from pevok.interviews.company import choices
from pevok.interviews.conductor import PlanQuestion
from pevok.interviews.follow_up import Exchange, ModelFollowUps
from pevok.providers.chat import open_model


class Provider(BaseModel):
    id: str
    name: str
    key: str | None
    """The setting that holds its key. The key itself never leaves the server."""
    ready: bool


KNOWN = {
    "anthropic": ("Anthropic", "ANTHROPIC_API_KEY", "langchain_anthropic"),
    "openai": ("OpenAI", "OPENAI_API_KEY", "langchain_openai"),
    "openrouter": ("OpenRouter", "OPENROUTER_API_KEY", "langchain_openrouter"),
    "google_genai": ("Google", "GOOGLE_API_KEY", "langchain_google_genai"),
    "ollama": ("Ollama, on your own computer", None, "langchain_ollama"),
}


def providers() -> list[Provider]:
    return [
        Provider(
            id=known,
            name=name,
            key=key,
            ready=find_spec(package) is not None and (key is None or bool(os.environ.get(key))),
        )
        for known, (name, key, package) in KNOWN.items()
    ]


def can_use(model: str) -> bool:
    return any(p.ready for p in providers() if p.id == model.partition(":")[0])


@lru_cache(maxsize=4)
def _open(model: str) -> ModelFollowUps:
    return ModelFollowUps(open_model(model))


class ChosenAI:
    """Follow-ups from the AI chosen now, but only for candidates who agreed to that one."""

    def __init__(self, sessions: Sessions, settings: Settings) -> None:
        self._sessions = sessions
        self._settings = settings

    async def suggest(
        self, question: PlanQuestion, exchange: list[Exchange], agreed: str | None
    ) -> str | None:
        async with self._sessions() as db:
            chosen = await choices(db, self._settings)
        if chosen.model is None or chosen.ai != agreed:
            return None
        return await _open(chosen.model).suggest(question, exchange)
