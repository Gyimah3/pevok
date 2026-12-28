"""How long a practice has taken."""

from datetime import datetime
from typing import NamedTuple

AWAY = 30
"""The page checks in more often than this. A longer silence is not practising."""
GRACE = 10
"""Seconds an answer may arrive late, for a slow connection."""


class Clock(NamedTuple):
    used: float
    seen_at: datetime | None
    """Empty while the clock stands still."""


def tick(clock: Clock, now: datetime, real: bool) -> Clock:
    if clock.seen_at is None:
        return Clock(clock.used, now)
    passed = max((now - clock.seen_at).total_seconds(), 0)
    return Clock(clock.used + (passed if real else min(passed, AWAY)), now)


def pause(clock: Clock, now: datetime) -> Clock:
    if clock.seen_at is None:
        return clock
    return Clock(tick(clock, now, real=False).used, None)
