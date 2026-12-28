"""The one place that opens an AI model, whichever company runs it."""

import os
from importlib.util import find_spec
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from pevok.providers.trouble import CannotOpen

OWN = "own"


class OwnAI(NamedTuple):
    """A server that speaks the OpenAI format, such as vLLM, LM Studio or a company's gateway."""

    url: str
    key: str = ""


class Provider(NamedTuple):
    name: str
    setting: str | None
    """What must be set on the server before it can be used."""
    package: str


PROVIDERS = {
    "anthropic": Provider("Anthropic", "ANTHROPIC_API_KEY", "langchain_anthropic"),
    "openai": Provider("OpenAI", "OPENAI_API_KEY", "langchain_openai"),
    "openrouter": Provider("OpenRouter", "OPENROUTER_API_KEY", "langchain_openrouter"),
    "google_genai": Provider("Google", "GOOGLE_API_KEY", "langchain_google_genai"),
    "ollama": Provider("Ollama, on your own computer", None, "langchain_ollama"),
    OWN: Provider("Your own AI server", "PEVOK_OWN_AI_URL", "langchain_openai"),
}


def is_ready(provider: str, own: OwnAI | None) -> bool:
    known = PROVIDERS.get(provider)
    if known is None or find_spec(known.package) is None:
        return False
    if provider == OWN:
        return own is not None
    return known.setting is None or bool(os.environ.get(known.setting))


def company_of(model: str, own: OwnAI | None) -> str:
    """Who receives what we send. A candidate agrees to exactly this.

    An own server is known by its address, so moving it elsewhere needs a new agreement.
    """
    provider = model.partition(":")[0]
    if provider == OWN and own is not None:
        return f"{OWN}:{urlsplit(own.url).hostname}"
    return provider


def open_model(name: str, own: OwnAI | None = None) -> BaseChatModel:
    """`name` is provider:model, for example ollama:some-model."""
    provider, _, model = name.partition(":")
    if not provider or not model:
        raise ValueError(f"Write the model as provider:model, not {name!r}")
    extra: dict[str, Any] = {}
    if provider == OWN:
        if own is None:
            raise CannotOpen(f"Set PEVOK_OWN_AI_URL to use {name}")
        extra = {
            "model_provider": "openai",
            "base_url": own.url,
            # Always sent, or the library would send this server the real OpenAI key.
            "api_key": own.key or "none",
            "use_responses_api": False,  # Few other servers have the newer format.
        }
    try:
        opened: BaseChatModel = init_chat_model(model if extra else name, **extra)
    except Exception as error:  # Every provider raises its own error types.
        raise CannotOpen(f"Could not open {name}: {error}") from error
    return opened
