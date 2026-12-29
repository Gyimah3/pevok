"""One follow-up is certain where it matters most. Our code decides that, never the AI."""

from typing import Any
from uuid import uuid4

import pytest

from pevok.db.tables import Event
from pevok.interviews.conductor import Important, Plan, PlanQuestion, Progress
from pevok.interviews.follow_up import Covered, LeadDecision
from pevok.interviews.harness import HINTS_FROM, Notebook, replay
from pevok.interviews.question_checks import unfair

FIX = "I profiled it and added an index. It felt better."
CAUSE, CHECK = "How did you read the profile?", "How did you know it was better?"
PREPARED = "What would have told you it had not worked?"
Said = tuple[str, dict[str, Any]]


def book(
    *said: Said,
    important: tuple[str, ...] = ("the check",),
    prepared: dict[str, str] | None = None,
    hint: str = "",
) -> Notebook:
    """`said` are answers to question a, each with what its question event says."""
    uid = uuid4()
    asked = {"looking_for": "the cause\nthe check", "seconds": 60, "max_follow_ups": 3}
    a = PlanQuestion(id="a", text="Tell me about a fix.", deeper=prepared or {}, **asked)
    b = PlanQuestion(id="b", text="And a mistake?", **asked)
    marked = [Important(question="a", point=p) for p in important]
    plan = Plan(
        title="Engineer",
        company="Example",
        seconds=600,
        questions=[a, b],
        important=marked or [Important(question="b", point="the check")],
    )
    history: list[Event] = []

    def add(kind: str, data: dict[str, Any]) -> None:
        history.append(Event(interview_id=uid, seq=len(history) + 1, kind=kind, data=data))

    for turn, (words, shown) in enumerate(said, 1):
        same = {"turn": turn, "question_id": "a"}
        add("question", {**same, "text": f"Question {turn}?", "follow_up": turn > 1, **shown})
        add("answer", {**same, "text": words})
    if hint:
        add("hint", {"question_id": "a", "text": hint, "by": "x"})
    return replay(uid, plan, Progress(question=0, turn=len(said), status="thinking"), history)


def reply(cause: str = "", check: str = "", **more: Any) -> LeadDecision:
    asks = {"asks": (CAUSE, CHECK)} | more
    first, second = asks.pop("asks")
    return LeadDecision(
        points=[Covered(n=1, words=cause, ask=first), Covered(n=2, words=check, ask=second)], **asks
    )


ALL = {"cause": "profiled it", "check": "felt better"}


def test_a_complete_answer_to_what_matters_most_still_gets_one_follow_up() -> None:
    review = book((FIX, {})).review(reply(**ALL))
    assert (review.words, review.easier) == (CHECK, False)
    assert review.record is not None
    assert (review.record["asked"], review.record["why"]) == (2, "deeper")
    assert [c["point"] for c in review.record["covered"]] == [1, 2]


def test_other_questions_get_one_only_when_something_is_missing() -> None:
    other = book((FIX, {}), important=())
    assert other.review(reply(**ALL)).words is None
    assert other.review(reply(cause="profiled it")).words == CHECK


def test_only_one_deeper_question_even_when_more_are_allowed() -> None:
    assert book((FIX, {}), ("I timed it.", {})).review(reply(**ALL)).words is None


def test_with_two_things_that_matter_the_ai_says_where_to_dig() -> None:
    both = book((FIX, {}), important=("the cause", "the check"))
    assert both.review(reply(**ALL, deeper=2)).words == CHECK
    assert both.review(reply(**ALL, deeper=1)).words == CAUSE
    assert both.review(reply(**ALL, deeper=99)).words == CAUSE


def test_the_ai_cannot_send_us_to_something_that_matters_less() -> None:
    assert book((FIX, {})).review(reply(**ALL, deeper=1)).words == CHECK


def test_what_is_missing_comes_first_and_the_important_part_before_the_rest() -> None:
    assert book(("It was fine.", {})).review(reply()).words == CHECK
    found = book((FIX, {})).review(reply(check="felt better"))
    assert found.words == CAUSE and found.record is not None and found.record["why"] == "missing"


@pytest.mark.parametrize(
    "bad", ["", "Why did you stutter?", "Question 1?", "Did you test it?", "What was the check?"]
)
def test_the_prepared_question_steps_in_when_the_ai_writes_a_poor_one(bad: str) -> None:
    review = book((FIX, {}), prepared={"the check": PREPARED}).review(
        reply(**ALL, asks=(CAUSE, bad))
    )
    assert review.words == PREPARED
    assert review.record is not None and review.record["asked"] == 2


def test_a_yes_or_no_question_is_better_than_none() -> None:
    asked = reply(**ALL, asks=(CAUSE, "Did you test it?"))
    assert book((FIX, {})).review(asked).words == "Did you test it?"


def test_a_prepared_question_passes_the_same_checks() -> None:
    unfair_one = book((FIX, {}), prepared={"the check": "What is your religion?"})
    review = unfair_one.review(reply(**ALL, asks=(CAUSE, "")))
    assert (review.words, review.blocked) == (None, "private")


def test_without_an_ai_the_prepared_question_is_asked_once() -> None:
    prepared = {"the check": PREPARED}
    review = book((FIX, {}), prepared=prepared).review(None)
    assert (review.words, review.probe, review.record) == (PREPARED, 2, None)
    assert book((FIX, {}), ("I timed it.", {}), prepared=prepared).review(None).words is None
    assert book((FIX, {}), prepared=prepared, important=()).review(None).words is None
    assert book((FIX, {})).review(None).words is None


def test_i_dont_know_gets_one_easier_question() -> None:
    easier = "If a page got slow tomorrow, what would you look at first?"
    stuck = reply(stuck=True, asks=(CAUSE, easier))
    review = book(("I don't know.", {})).review(stuck)
    assert (review.words, review.easier) == (easier, True)
    assert review.record is not None and review.record["why"] == "easier"
    again = book(("I don't know.", {}), ("No idea.", {"easier": True})).review(stuck)
    assert again.words is None


def test_the_prepared_question_never_presses_someone_who_does_not_know() -> None:
    stuck = reply(stuck=True, asks=("", ""))
    assert book(("No.", {}), prepared={"the check": PREPARED}).review(stuck).words is None


def test_not_knowing_one_part_is_not_being_stuck() -> None:
    said = "I profiled it. I don't know if it got better."
    review = book((said, {})).review(reply(cause="profiled it", stuck=True))
    assert (review.words, review.easier) == (CHECK, False)


def test_an_answer_to_the_easier_question_never_proves_the_first_one() -> None:
    after = book(("I don't know.", {}), ("I would profile it.", {"easier": True}))
    review = after.review(reply(cause="would profile it"))
    assert review.record is not None and review.record["covered"] == []
    assert review.words is None


def test_a_watcher_still_comes_first() -> None:
    asked = reply(**ALL)
    asked.points.append(Covered(n=HINTS_FROM, words="", ask="Who else was there?"))
    assert book((FIX, {}), hint="ask about the team").review(asked).words == "Who else was there?"


@pytest.mark.parametrize(
    ("words", "reason"),
    [
        ("If a query was slow tomorrow, what would you check first?", None),
        ("When a customer is upset, how do you answer?", None),
        ("If it broke, what would you check, and how would you tell people?", "multiple"),
        ("When did it break, how did you fix it?", "multiple"),
    ],
)
def test_a_situation_and_one_question_is_one_question(words: str, reason: str | None) -> None:
    assert unfair(words) == reason


def test_a_small_ai_may_repeat_the_last_fields_inside_a_point() -> None:
    point = {"n": 1, "words": "", "ask": CAUSE, "deeper": 1, "stuck": False}
    read = LeadDecision.model_validate({"points": [point], "deeper": 1, "stuck": False})
    assert read.points == [Covered(n=1, ask=CAUSE)]
    with pytest.raises(ValueError):
        LeadDecision.model_validate({"points": [{**point, "score": 5}]})
