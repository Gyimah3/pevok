from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from pevok.interviews.conductor import (
    AWAY_LIMIT,
    GRACE_SECONDS,
    Ask,
    Finish,
    Pass,
    Plan,
    Progress,
    Skip,
    TimeUp,
    answered,
    came_back,
    end,
    may_follow_up,
    move_on,
    pass_on,
    start,
    time_up,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def later(seconds: float) -> datetime:
    return NOW + timedelta(seconds=seconds)


def plan(total: int = 600, *questions: dict[str, Any]) -> Plan:
    rows = questions or ({}, {}, {})
    return Plan.model_validate(
        {
            "title": "Engineer",
            "company": "Acme",
            "seconds": total,
            "questions": [
                {"id": f"q{n}", "text": f"Question {n}?", "looking_for": "x", "seconds": 100, **row}
                for n, row in enumerate(rows, start=1)
            ],
        }
    )


def asked(actions: list[Any]) -> list[str]:
    return [a.question_id for a in actions if isinstance(a, Ask)]


def test_it_starts_with_the_first_question() -> None:
    p, actions = start(plan(), Progress(), NOW)
    assert actions == [Ask(1, 1, "q1", "Question 1?", False, 100)]
    assert (p.status, p.turn, p.asked_at) == ("asking", 1, NOW)


def test_starting_twice_changes_nothing() -> None:
    p, _ = start(plan(), Progress(), NOW)
    assert start(plan(), p, later(5)) == (p, [])


def test_the_clock_stops_while_the_ai_thinks() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p = answered(p, later(30))
    assert (p.status, p.used, p.asked_at) == ("thinking", 30, None)
    p, actions = move_on(plan(), p, later(500), None)
    assert asked(actions) == ["q2"]
    assert p.used == 30


def test_a_follow_up_stays_on_the_question_and_then_moves_on() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p = answered(p, later(10))
    assert may_follow_up(plan(), p)
    p, actions = move_on(plan(), p, later(10), "Why?")
    assert actions == [Ask(2, 1, "q1", "Why?", True, 60)]
    p = answered(p, later(20))
    assert not may_follow_up(plan(), p)
    p, actions = move_on(plan(), p, later(20), "Another one?")
    assert asked(actions) == ["q2"]


def test_no_follow_up_when_it_would_steal_time_from_a_required_question() -> None:
    tight = plan(310)
    p, _ = start(tight, Progress(), NOW)
    assert may_follow_up(tight, answered(p, later(50)))
    assert not may_follow_up(tight, answered(p, later(51)))


def test_an_optional_question_is_skipped_to_protect_a_required_one() -> None:
    mixed = plan(250, {}, {"required": False}, {})
    p, _ = start(mixed, Progress(), NOW)
    p, actions = move_on(mixed, answered(p, later(100)), later(100), None)
    assert actions == [Skip("q2", "skipped"), Ask(2, 3, "q3", "Question 3?", False, 100)]


def test_an_optional_question_is_asked_when_there_is_time() -> None:
    mixed = plan(300, {}, {"required": False}, {})
    p, _ = start(mixed, Progress(), NOW)
    _, actions = move_on(mixed, answered(p, later(100)), later(100), None)
    assert asked(actions) == ["q2"]


def test_a_question_never_gets_more_than_the_time_left() -> None:
    p = Progress(status="thinking", turn=1, question=0, used=560)
    _, actions = move_on(plan(), p, NOW, None)
    assert actions == [Ask(2, 2, "q2", "Question 2?", False, 40)]


def test_no_time_left_ends_it_and_names_what_was_not_asked() -> None:
    p = Progress(status="thinking", turn=1, question=0, used=600)
    p, actions = move_on(plan(), p, NOW, None)
    assert actions == [Skip("q2", "not_asked"), Skip("q3", "not_asked"), Finish()]
    assert p.status == "finished"


def test_the_last_answer_ends_it() -> None:
    one = plan(100, {"max_follow_ups": 0})
    p, _ = start(one, Progress(), NOW)
    p, actions = move_on(one, answered(p, later(5)), later(5), None)
    assert (p.status, actions) == ("finished", [Finish()])


def test_time_up_moves_to_the_next_question() -> None:
    p, _ = start(plan(), Progress(), NOW)
    late = later(100 + GRACE_SECONDS)
    p, actions = time_up(plan(), p, 1, late, late)
    assert actions == [TimeUp("q1"), Ask(2, 2, "q2", "Question 2?", False, 100)]
    assert p.used == 100


def test_an_early_or_old_alarm_does_nothing() -> None:
    p, _ = start(plan(), Progress(), NOW)
    assert time_up(plan(), p, 1, later(99), later(99)) == (p, [])
    assert time_up(plan(), p, 0, later(500), later(500)) == (p, [])
    thinking = answered(p, later(5))
    assert time_up(plan(), thinking, 1, later(500), later(500)) == (thinking, [])


def test_a_backwards_server_clock_never_gives_time_back() -> None:
    p, _ = start(plan(), Progress(), NOW)
    assert answered(p, later(-50)).used == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"seconds": 250},  # The required questions need 300.
        {"questions": []},
        {"questions": [{"id": "a", "text": "A?", "looking_for": "x", "seconds": 30}] * 2},
    ],
)
def test_a_plan_that_cannot_work_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate({**plan().model_dump(), **bad})


# Losing the connection


def test_time_lost_offline_is_given_back() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p, actions = came_back(plan(), p, later(20), later(50))
    assert (p.asked_at, p.credited, actions) == (later(30), 30, [])
    assert answered(p, later(60)).used == 30


def test_only_two_minutes_are_given_back_in_total() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p, _ = came_back(plan(), p, later(10), later(100))
    p, _ = came_back(plan(), p, later(110), later(300))
    assert p.credited == AWAY_LIMIT == 120


def test_time_before_the_question_was_shown_is_not_given_back() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p, _ = came_back(plan(), p, later(-500), later(5))
    assert p.credited == 5


def test_coming_back_while_the_ai_thinks_changes_nothing() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p = answered(p, later(5))
    assert came_back(plan(), p, later(5), later(90)) == (p, [])


def test_the_alarm_waits_for_someone_who_is_offline() -> None:
    p, _ = start(plan(), Progress(), NOW)
    assert time_up(plan(), p, 1, later(200), later(50)) == (p, [])


def test_the_next_question_is_not_shown_to_someone_who_is_gone() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p, actions = time_up(plan(), p, 1, later(230), later(50))
    assert (p.status, actions) == ("waiting", [TimeUp("q1")])
    p, actions = came_back(plan(), p, later(50), later(9000))
    assert asked(actions) == ["q2"]
    assert p.asked_at == later(9000)


# The candidate's own choices


def test_passing_on_a_question_counts_only_the_time_used() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p, actions = pass_on(plan(), p, later(10))
    assert actions == [Pass("q1"), Ask(2, 2, "q2", "Question 2?", False, 100)]
    assert p.used == 10


def test_ending_early_names_what_was_not_asked() -> None:
    p, _ = start(plan(), Progress(), NOW)
    p, actions = end(plan(), p)
    assert actions == [Skip("q2", "not_asked"), Skip("q3", "not_asked"), Finish(early=True)]
    assert end(plan(), p) == (p, [])


def test_extra_time_stretches_everything() -> None:
    longer = plan(600).with_extra_time()
    assert (longer.seconds, longer.questions[0].seconds, longer.follow_up_seconds) == (900, 150, 90)
