"""The few things a report shows first. We suggest them, the employer decides."""

from pevok.interviews.conductor import Important
from pevok.interviews.important import chosen, suggested
from pevok.interviews.templates import Draft, plan_of
from tests.integration.helpers import plan


def names(found: list[Important]) -> list[str]:
    return [f"{i.question} {i.point}" for i in found]


def test_we_suggest_what_comes_first_in_each_must_ask_question() -> None:
    made = plan(
        {"looking_for": "a1\na2\na3"},
        {"looking_for": "b1\nb2", "required": False},
        {"looking_for": "c1\nc2"},
    )
    assert names(suggested(made.questions)) == ["q1 a1", "q1 a2", "q2 b1", "q3 c1", "q3 c2"]


def test_never_more_than_five_even_with_fifty_questions() -> None:
    made = plan(*({} for _ in range(50)), seconds=3000)
    assert names(suggested(made.questions)) == [f"q{n} secret aim {n}" for n in range(1, 6)]


def test_must_ask_questions_come_before_optional_ones() -> None:
    made = plan(*({"required": n > 2} for n in range(1, 8)))
    assert [i.question for i in suggested(made.questions)] == ["q3", "q4", "q5", "q6", "q7"]


def test_their_choice_wins_in_the_order_of_the_interview() -> None:
    made = plan({"looking_for": "- a1\na2"}, {"looking_for": "b1"})
    picked = [Important(question="q2", point="b1"), Important(question="q1", point="a2")]
    assert names(chosen(picked, made.questions)) == ["q1 a2", "q2 b1"]


def test_a_choice_that_is_no_longer_there_is_left_out() -> None:
    made = plan({"looking_for": "a1\na2"})
    gone = Important(question="q1", point="old words")
    kept = Important(question="q1", point="a2")
    assert names(chosen([gone, kept], made.questions)) == ["q1 a2"]
    assert names(chosen([gone], made.questions)) == ["q1 a1", "q1 a2"]
    assert names(chosen(None, made.questions)) == ["q1 a1", "q1 a2"]


def test_the_choice_is_copied_into_the_invitation() -> None:
    questions = [{"id": "a", "text": "What broke?", "looking_for": "the cause\nthe fix"}]
    draft = {"title": "Engineer", "company": "Acme", "questions": questions}
    assert names(plan_of(Draft.model_validate(draft)).important) == ["a the cause", "a the fix"]
    picked = Draft.model_validate(
        {**draft, "important": [{"question": "a", "point": "the fix"}]},
    )
    assert names(plan_of(picked).important) == ["a the fix"]
