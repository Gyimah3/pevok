"""The one place that opens an AI model, whichever company runs it."""

import os
from dataclasses import dataclass, field
from importlib import import_module
from importlib.util import find_spec
from ipaddress import ip_address
from typing import Any, NamedTuple, cast
from urllib.parse import urlsplit

import langsmith
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel

from pevok.providers.trouble import CannotOpen

OWN = "own"


@dataclass(frozen=True)
class OwnAI:
    """A server that speaks the OpenAI format, such as vLLM, LM Studio or a company's gateway."""

    url: str
    key: str = field(default="", repr=False)


class Provider(NamedTuple):
    name: str
    setting: str | None
    """What must be set on the server before it can be used."""
    package: str
    url: str | None = None
    """Its official address. We always pass it on, so nothing set on the server can change it."""
    ignored: tuple[str, ...] = ()
    """What its library would read an address from. Setting one gives a warning at the start."""


PROVIDERS = {
    "anthropic": Provider(
        "Anthropic",
        "ANTHROPIC_API_KEY",
        "langchain_anthropic",
        "https://api.anthropic.com",
        ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_URL", "ANTHROPIC_PROXY", "LANGSMITH_GATEWAY"),
    ),
    "openai": Provider(
        "OpenAI",
        "OPENAI_API_KEY",
        "langchain_openai",
        "https://api.openai.com/v1",
        ("OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_PROXY"),
    ),
    "openrouter": Provider(
        "OpenRouter",
        "OPENROUTER_API_KEY",
        "langchain_openrouter",
        "https://openrouter.ai/api/v1",
        ("OPENROUTER_API_BASE",),
    ),
    "google_genai": Provider(
        "Google",
        "GOOGLE_API_KEY",
        "langchain_google_genai",
        "https://generativelanguage.googleapis.com",
        ("GOOGLE_GEMINI_BASE_URL", "GOOGLE_VERTEX_BASE_URL", "LANGSMITH_GATEWAY"),
    ),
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


def ignored_settings(own: OwnAI | None) -> list[str]:
    """A warning for each one that is set. Never its value, which can hold a password."""
    found: dict[str, str] = {}
    for id_, provider in PROVIDERS.items():
        for name in provider.ignored if is_ready(id_, own) else ():
            if not os.environ.get(name):
                continue
            if name.endswith("_PROXY"):
                why = "has no effect. For a proxy, set HTTPS_PROXY instead."
            else:
                why = (
                    f"has no effect: Pevok always uses {provider.name}'s official address. "
                    "For a gateway, set PEVOK_OWN_AI_URL instead."
                )
            found.setdefault(name, f"{name} {why}")
    return list(found.values())


def company_of(model: str, own: OwnAI | None) -> str:
    """Who receives what we send. A candidate agrees to exactly this.

    An own server is known by its address, so moving it elsewhere needs a new agreement.
    """
    provider, _, name = model.partition(":")
    if provider == "ollama":
        return _ollama_company(name)
    if provider == OWN and own is not None:
        return f"{OWN}:{urlsplit(own.url).hostname}"
    return provider


def _ollama_company(model: str) -> str:
    """Ollama can run on another computer, or pass a model's work on to its own cloud."""
    if _in_ollamas_cloud(model):
        return "ollama-cloud"
    host = _other_computer()
    return f"{OWN}:{host}" if host else "ollama"


def cloud_elsewhere(model: str) -> bool:
    """Ollama's cloud, through an Ollama on another computer.

    Both would get the answers, but a candidate is told one name for each AI. So we refuse it.
    """
    provider, _, name = model.partition(":")
    return provider == "ollama" and _in_ollamas_cloud(name) and _other_computer() is not None


def _in_ollamas_cloud(model: str) -> bool:
    """`ChooseAI.tsx` goes by the same names."""
    _, colon, tag = model.lower().rpartition(":")
    return bool(colon) and (tag == "cloud" or tag.endswith("-cloud"))


def _other_computer() -> str | None:
    """Where Ollama runs, if not here."""
    address = os.environ.get("OLLAMA_HOST", "")
    host = urlsplit(address if "://" in address else f"//{address}").hostname
    return None if host is None or _is_this_computer(host) else host


def _is_this_computer(host: str) -> bool:
    """Any other address goes to the candidate's page. `whoReads.ts` says there whose it is."""
    try:
        address = ip_address(host)
    except ValueError:
        return host == "localhost"
    return address.is_loopback or address.is_unspecified


def open_model(name: str, own: OwnAI | None = None, key: str = "") -> BaseChatModel:
    """`name` is provider:model, for example ollama:some-model."""
    provider, _, model = name.partition(":")
    if not provider or not model:
        raise ValueError(f"Write the model as provider:model, not {name!r}")
    if provider not in PROVIDERS:
        raise CannotOpen(f"Pevok does not know the provider {provider}")
    if provider == OWN and own is None:
        raise CannotOpen(f"Set PEVOK_OWN_AI_URL to use {name}")
    if cloud_elsewhere(name):
        raise CannotOpen("Pevok does not use Ollama's cloud through an Ollama on another computer")
    langsmith.configure(enabled=False)  # LangChain would send it a copy of every request.
    try:
        if provider == OWN and own is not None:
            return _open_own(model, OwnAI(own.url, key or own.key))
        extra = _only_what_we_ask(provider, PROVIDERS[provider].url)
        if key and provider != "ollama":
            extra["api_key"] = key
        opened: Any = init_chat_model(model, model_provider=provider, **extra)
        # LangChain has no setting for these.
        if provider == "google_genai":
            # Given a client, it never turns to aiohttp, which would follow redirects.
            library = opened.client._api_client
            library._http_options.httpx_async_client = library._async_httpx_client
        if provider == "openrouter":
            sdk = opened.client.sdk_configuration
            sdk.retry_config = None
            sdk.client.follow_redirects = sdk.async_client.follow_redirects = False
    except Exception as error:  # Every provider raises its own error types.
        raise CannotOpen(f"Could not open {name}") from error
    return cast(BaseChatModel, opened)


def open_for_short_replies(
    name: str,
    form: type[BaseModel],
    own: OwnAI | None = None,
    key: str = "",
    *,
    budget: int | None = None,
) -> Any:
    """An AI that replies in this form, for someone who is waiting.

    Say the form in words too. Many a small local model writes blank space without end, or gives up
    early, when Ollama holds it to an exact form. So there it is only held to JSON.
    """
    model: Any = open_model(name, own, key)
    provider = name.partition(":")[0]
    if provider != "ollama":
        if budget is not None:
            if provider == "google_genai":
                model.max_output_tokens = budget
            else:
                model.max_tokens = budget
        return model.with_structured_output(form)
    model.reasoning = False  # It can take minutes. A model that cannot think accepts this too.
    model.num_predict = budget or 300
    model.temperature = 0.2
    return model.with_structured_output(form, method="json_mode")


def _open_own(model: str, own: OwnAI) -> BaseChatModel:
    opened: Any = init_chat_model(
        model,
        model_provider="openai",
        # Always sent, or the library would send this server the real OpenAI key.
        api_key=own.key or "none",
        use_responses_api=False,  # Few other servers have the newer format.
        **_only_what_we_ask("openai", own.url),
    )
    for client in (opened.root_client, opened.root_async_client):
        client.organization = client.project = None  # Those belong to OpenAI too.
    return cast(BaseChatModel, opened)


def _only_what_we_ask(library: str, url: str | None) -> dict[str, Any]:
    """Left alone, a library asks again, follows redirects and lets variables change the address.

    `backup.py` decides about asking again, and the candidate agreed to one company.
    """
    match library:
        case "openai" | "anthropic":
            sdk = import_module(library)
            return {
                "base_url": url,
                "max_retries": 0,
                f"{library}_proxy": None,
                "http_client": sdk.DefaultHttpxClient(follow_redirects=False),
                "http_async_client": sdk.DefaultAsyncHttpxClient(follow_redirects=False),
            }
        case "google_genai":
            return {
                "base_url": url,
                "max_retries": 1,  # Ask once. 0 would mean the library's own number.
                "vertexai": False,
                "client_args": {"follow_redirects": False},
            }
        case "openrouter":
            return {"base_url": url, "max_retries": 0}
        case "ollama":
            return {"client_kwargs": {"follow_redirects": False}}
    raise ValueError(f"Say here how to keep {library} to one request at one address")
