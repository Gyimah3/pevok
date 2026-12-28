"""What went wrong with a provider, in words that say what to do about it."""

from collections.abc import Iterator
from enum import StrEnum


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


HOPELESS = frozenset({Trouble.KEY, Trouble.MODEL, Trouble.MONEY})
"""Asking the same one again gives the same result."""

NO_MONEY = ("insufficient_quota", "credit balance", "billing")
BAD_KEY = ("api key", "api_key")


def trouble(error: BaseException) -> Trouble:
    """Never show or log the error's own text: it can hold a key or a candidate's words."""
    found = [_sort(one) for one in _with_causes(error)]
    # "Bad reply" says the least, because many libraries wrap a lost connection in it.
    unclear = (Trouble.FORMAT, Trouble.UNKNOWN)
    clear = [kind for kind in found if kind not in unclear]
    return clear[0] if clear else min(found, key=unclear.index)


def _sort(error: BaseException) -> Trouble:
    if isinstance(error, CannotOpen):
        return Trouble.KEY
    status, words = _status(error), str(error).lower()
    if status is not None and status >= 400:
        if status == 402 or any(sign in words for sign in NO_MONEY):
            return Trouble.MONEY
        if status in (401, 403) or (status == 400 and any(sign in words for sign in BAD_KEY)):
            return Trouble.KEY
        if status == 404:
            return Trouble.MODEL
        if status == 408:
            return Trouble.UNREACHABLE
        return Trouble.BUSY if status == 429 or status >= 500 else Trouble.FORMAT
    name = type(error).__name__.lower()
    if isinstance(error, (TimeoutError, ConnectionError)) or "timeout" in name or "connect" in name:
        return Trouble.UNREACHABLE
    return Trouble.FORMAT if isinstance(error, ValueError) else Trouble.UNKNOWN


def _status(error: BaseException) -> int | None:
    for field in ("status_code", "code", "status"):
        value = getattr(error, field, None)
        if isinstance(value, int):
            return value
    return None


def _with_causes(error: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    now: BaseException | None = error
    while now is not None and id(now) not in seen:
        seen.add(id(now))
        yield now
        now = now.__cause__ or now.__context__
