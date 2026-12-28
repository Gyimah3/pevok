"""Asks the main provider, then the backup. One that keeps failing is left alone for a while."""

import time
from collections.abc import Awaitable, Callable, Sequence

from pevok.providers.trouble import HOPELESS, Trouble, trouble

TRIES = 2
"""In total, so a candidate waits no longer when there is a backup."""


class AllResting(Exception):
    """Every provider failed again and again just now."""


class Rest:
    """Remembers who keeps failing. Each server process has its own."""

    def __init__(
        self, after: int = 3, seconds: float = 60, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._after = after
        self._seconds = seconds
        self._clock = clock
        self._failures: dict[str, int] = {}
        self._until: dict[str, float] = {}

    def resting(self, name: str) -> bool:
        return self._clock() < self._until.get(name, float("-inf"))

    def failed(self, name: str) -> None:
        self._failures[name] = self._failures.get(name, 0) + 1
        if self._failures[name] >= self._after:
            self._until[name] = self._clock() + self._seconds

    def worked(self, name: str) -> None:
        self._failures.pop(name, None)
        self._until.pop(name, None)


async def first_good[T](names: Sequence[str], ask: Callable[[str], Awaitable[T]], rest: Rest) -> T:
    """The first good reply. Raises the last error if there is none."""
    awake = [name for name in names if not rest.resting(name)]
    if not awake:
        raise AllResting
    order = (awake * TRIES)[:TRIES]
    failure: Exception | None = None
    for at, name in enumerate(order):
        try:
            reply = await ask(name)
        except Exception as error:
            failure = error
            kind = trouble(error)
            if kind is not Trouble.FORMAT:  # That can be the fault of one strange answer.
                rest.failed(name)
            if kind in HOPELESS and name in order[at + 1 :]:
                break
        else:
            rest.worked(name)
            return reply
    assert failure is not None  # noqa: S101
    raise failure
