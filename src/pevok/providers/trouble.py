"""What went wrong with a provider, in words that say what to do about it."""

import json
from collections.abc import Iterator
from enum import StrEnum
from typing import Any


class Trouble(StrEnum):
    KEY = "key"
    """The key is missing, wrong or not allowed to do this."""
    MODEL = "model"
    """It does not know the model."""
    MONEY = "money"
    """The account has no credit left."""
    BUSY = "busy"
    """Too many requests, or a fault on its side."""
    UNREACHABLE = "unreachable"
    """No connection, or no reply in time."""
    FORMAT = "format"
    """It replied, but not in a way we can use."""
    UNKNOWN = "unknown"


class CannotOpen(ValueError):
    """It is not set up on this server, so nothing was sent."""


NO_MONEY = ("insufficient_quota", "billing_not_active")
"""What OpenAI calls an account that must pay first."""

HOPELESS = frozenset({Trouble.KEY, Trouble.MODEL, Trouble.MONEY})
"""Asking the same one again gives the same result."""

ABOUT_THIS_REQUEST = frozenset({400, 403, 413, 422})
"""Statuses that one candidate's words can cause, such as an answer the provider will not read."""


def trouble(error: BaseException) -> Trouble:
    """Never show or log the error's own text: it can hold a key or a candidate's words."""
    found = [_sort(one) for one in _with_causes(error)]
    # "Bad reply" says the least, because many libraries wrap a lost connection in it.
    unclear = (Trouble.FORMAT, Trouble.UNKNOWN)
    clear = [kind for kind in found if kind not in unclear]
    return clear[0] if clear else min(found, key=unclear.index)


def everyones(error: BaseException) -> bool:
    """Whether other candidates would surely get it too, so the provider needs a rest."""
    if any(_status(one) in ABOUT_THIS_REQUEST for one in _with_causes(error)):
        return False
    return trouble(error) not in (Trouble.FORMAT, Trouble.UNKNOWN)


def _sort(error: BaseException) -> Trouble:
    if isinstance(error, CannotOpen):
        return Trouble.KEY
    status = _status(error)
    if status is not None and status >= 300:
        return _sort_refusal(status, _details(error))
    # Every library has its own error types, so their names have to do.
    names = " ".join(kind.__name__ for kind in type(error).__mro__).lower()
    if isinstance(error, ConnectionError) or any(
        sign in names for sign in ("timeout", "connect", "transporterror")
    ):
        return Trouble.UNREACHABLE
    # TypeError: the libraries raise it when a reply is empty.
    if isinstance(error, (ValueError, TypeError)) or "finishreason" in names or "refusal" in names:
        return Trouble.FORMAT
    return Trouble.UNKNOWN


def _sort_refusal(status: int, details: dict[str, Any]) -> Trouble:
    """The text can repeat the candidate's words, so it counts only where theirs cannot be."""
    text = str(details.get("message", "")).lower()
    match status:
        case 402:
            return Trouble.MONEY
        case _ if details.get("code") in NO_MONEY or details.get("type") in NO_MONEY:
            return Trouble.MONEY
        case 400 if text.startswith("your credit balance is too low"):  # Anthropic
            return Trouble.MONEY
        case 400 if "API_KEY_INVALID" in _reasons(details):  # Google
            return Trouble.KEY
        case 400 if text.startswith(("api key not valid", "api key not found", "api key expired")):
            return Trouble.KEY
        case 400 if text.endswith("is not a valid model id"):  # OpenRouter
            return Trouble.MODEL
        case 403 if "input was flagged" in text:  # OpenRouter
            return Trouble.FORMAT
        case 401 | 403:
            return Trouble.KEY
        case 404:
            return Trouble.MODEL
        case 408:
            return Trouble.UNREACHABLE
        case 429:
            return Trouble.BUSY
    if status < 400:  # We follow no redirects, so the address is wrong.
        return Trouble.UNREACHABLE
    return Trouble.BUSY if status >= 500 else Trouble.FORMAT


def _status(error: BaseException) -> int | None:
    for field in ("status_code", "code", "status"):
        value = getattr(error, field, None)
        if isinstance(value, int):
            return value
    return None


def _details(error: BaseException) -> dict[str, Any]:
    """What the provider says about it: usually a message, a code and a type."""
    for field in ("body", "details", "error"):  # OpenAI and most others, Google, Ollama.
        found = getattr(error, field, None)
        if isinstance(found, str):
            try:
                found = json.loads(found)
            except ValueError:
                found = {"message": found}
        if isinstance(found, dict):
            inner = found.get("error")
            return inner if isinstance(inner, dict) else found
    return {}


def _reasons(details: dict[str, Any]) -> list[Any]:
    """Google's own codes for what is wrong. It keeps them apart from its words."""
    found = details.get("details")
    listed = found if isinstance(found, list) else []
    return [one.get("reason") for one in listed if isinstance(one, dict)]


def _with_causes(error: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    now: BaseException | None = error
    while now is not None and id(now) not in seen:
        seen.add(id(now))
        yield now
        now = now.__cause__ or now.__context__
