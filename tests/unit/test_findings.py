"""What the report says about each thing the employer asked for, from the saved record alone."""

from typing import Any

import pytest

from pevok.interviews.conductor import Important, Plan
from pevok.interviews.findings import Finding, findings, last_unread
from tests.integration.helpers import plan
from tests.unit.test_report import answer, asked, events

Row = tuple[str, dict[str, Any]]


def made(follow_ups: int = 1) -> Plan:
    return plan({"looking_for": "the cause\nthe check"}, follow_ups=follow_ups)


def read(turn: int, asked: int | None = None, *proof: tuple[int, int, int, int]) -> Row:
    covered = [dict(zip(("point", "answer_seq", "start", "end"), p, strict=True)) for p in proof]
    return "lead_review", {"turn": turn, "asked": asked, "covered": covered}


def of(*rows: Row, reading: bool = False, follow_ups: int = 1) -> list[Finding]:
    return findings(made(follow_ups), events(*rows), reading={1, 2} if reading else set())


FIRST = [asked(1, "q1", "Question 1?"), answer(1, "q1", "An index was missing.")]
AGAIN = [asked(2, "q1", "How did you check?", True), answer(2, "q1", "I don't know.")]
CAUSE = (1, 2, 3, 20)


def test_evidence_is_their_own_words_and_where_they_are() -> None:
    cause, check = of(*FIRST, read(1, 2, CAUSE), *AGAIN, read(2))
    assert cause == Finding(
        question="q1",
        point="the cause",
        state="evidence",
        words="index was missing",
        important=True,
        part=0,
        start=3,
        end=20,
    )
    assert (check.state, check.words, check.part) == ("not_enough", "I don't know.", 1)


def test_evidence_stays_when_a_later_reading_misses_it() -> None:
    assert of(*FIRST, read(1, 2, CAUSE), *AGAIN, read(2, None))[0].state == "evidence"


def test_what_we_had_no_time_to_ask_does_not_count_against_them() -> None:
    assert [f.state for f in of(*FIRST, read(1, None, CAUSE))] == ["evidence", "not_asked"]


def test_with_no_follow_up_left_the_answer_was_not_enough() -> None:
    found = of(*FIRST, read(1, None, CAUSE), follow_ups=0)[1]
    assert (found.state, found.words) == ("not_enough", "An index was missing.")


def test_a_follow_up_that_was_never_shown_is_not_asked() -> None:
    rows = [*FIRST, read(1, 2, CAUSE), ("finished", {"early": True})]
    assert of(*rows)[1].state == "not_asked"


@pytest.mark.parametrize(
    ("why", "state"),
    [
        ("passed", "not_enough"),
        ("time_up", "not_enough"),
        ("skipped", "not_asked"),
        ("not_asked", "not_asked"),
    ],
)
def test_no_answer(why: str, state: str) -> None:
    shown = [asked(1, "q1", "Question 1?")] if state == "not_enough" else []
    found = of(*shown, (why, {"question_id": "q1"}))
    assert [(f.state, f.words) for f in found] == [(state, "")] * 2


def test_an_answer_nobody_read_is_never_called_not_enough() -> None:
    assert [f.state for f in of(*FIRST)] == ["not_checked"] * 2
    assert [f.state for f in of(*FIRST, reading=True)] == ["checking"] * 2
    # Evidence that was already found stays, whatever happens to the next reading.
    later = of(*FIRST, read(1, 2, CAUSE), *AGAIN, reading=True)
    assert [f.state for f in later] == ["evidence", "checking"]


def test_only_the_last_answer_must_be_read_because_a_reading_covers_the_ones_before() -> None:
    first_failed = [*FIRST, *AGAIN, read(2, None, CAUSE)]
    assert last_unread(made(), events(*first_failed)) == set()
    assert last_unread(made(), events(*FIRST, read(1, 2), *AGAIN)) == {2}


def test_a_point_nobody_reached_yet_is_not_asked() -> None:
    assert [f.state for f in of()] == ["not_asked"] * 2
    assert [f.state for f in of(asked(1, "q1", "Question 1?"))] == ["not_asked"] * 2


def test_only_the_chosen_things_are_important() -> None:
    picked = made().model_copy(update={"important": [Important(question="q1", point="the check")]})
    assert [f.important for f in findings(picked, [], set())] == [False, True]


def test_an_older_interview_without_a_choice_still_has_a_short_list() -> None:
    old = plan(*({"looking_for": "one\ntwo"} for _ in range(20)), seconds=3000)
    assert sum(f.important for f in findings(old, [], set())) == 5
