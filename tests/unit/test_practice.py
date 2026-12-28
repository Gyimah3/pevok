from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest

from pevok.practice.clock import AWAY, Clock, pause, tick
from pevok.practice.questions import BANK, CHECKS, choose, text_for

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)


def later(seconds: float) -> datetime:
    return NOW + timedelta(seconds=seconds)


def test_the_bank_is_complete() -> None:
    assert Counter(q.kind for q in BANK.values()) == dict.fromkeys(
        ("screen", "past", "tech", "case", "customer"), 5
    )
    for q in BANK.values():
        assert len(q.checks) == 3 and set(q.checks) <= set(CHECKS)
        assert len(set(q.texts)) == 3 and all(q.texts)


def test_each_kind_takes_turns() -> None:
    chosen = choose(["past", "tech"], 4, tried=Counter())
    assert [BANK[c].kind for c in chosen] == ["past", "tech", "past", "tech"]
    assert len(set(chosen)) == 4


def test_new_questions_come_first() -> None:
    first = choose(["past"], 3, tried=Counter())
    second = choose(["past"], 3, tried=Counter(first))
    assert not set(first) & set(second[:2])
    assert len(set(second)) == 3


def test_never_more_than_there_are() -> None:
    assert len(choose(["past"], 9, tried=Counter())) == 5


@pytest.mark.parametrize("level", [0, 1, 2])
def test_words_for_each_level(level: int) -> None:
    assert text_for("s1", level) == BANK["s1"].texts[level]


def test_time_away_does_not_count_in_a_kind_practice() -> None:
    clock = tick(Clock(0, NOW), later(10), real=False)
    assert clock == Clock(10, later(10))
    back = tick(clock, later(5000), real=False)
    assert back == Clock(10 + AWAY, later(5000))


def test_time_away_counts_in_a_real_one() -> None:
    assert tick(Clock(0, NOW), later(5000), real=True).used == 5000


def test_a_paused_clock_stands_still() -> None:
    paused = pause(Clock(0, NOW), later(10))
    assert paused == Clock(10, None)
    assert tick(paused, later(600), real=False) == Clock(10, later(600))
