import pytest

from pevok.interviews.run import Refused
from pevok.interviews.templates import Draft, missing, plan_of

QUESTION = {
    "id": "a",
    "text": "What did you build?",
    "looking_for": "Who used it",
    "follow_up_about": "what went wrong",
    "seconds": 240,
}


def draft(**changes: object) -> Draft:
    good = {"title": "Engineer", "company": "Acme", "minutes": 10, "follow_ups": 2}
    return Draft.model_validate({**good, "questions": [QUESTION], **changes})


def test_a_finished_draft_becomes_a_plan() -> None:
    assert missing(draft()) == []
    plan = plan_of(draft())
    assert (plan.title, plan.company, plan.seconds) == ("Engineer", "Acme", 600)
    question = plan.questions[0]
    assert (question.max_follow_ups, question.follow_up_about) == (2, "what went wrong")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"title": "  "}, "title"),
        ({"company": ""}, "company"),
        ({"questions": []}, "no_questions"),
        ({"questions": [{**QUESTION, "text": " "}]}, "question_1"),
        ({"questions": [QUESTION, {**QUESTION, "id": "b", "looking_for": ""}]}, "question_2"),
        ({"minutes": 5, "questions": [QUESTION, {**QUESTION, "id": "b"}]}, "too_long"),
    ],
)
def test_what_is_still_missing(changes: dict[str, object], reason: str) -> None:
    assert missing(draft(**changes)) == [reason]
    with pytest.raises(Refused, match="not_finished"):
        plan_of(draft(**changes))


def test_optional_questions_may_go_over_the_time() -> None:
    extra = {**QUESTION, "id": "b", "required": False, "seconds": 600}
    assert missing(draft(questions=[QUESTION, extra])) == []


def test_two_questions_cannot_share_an_id() -> None:
    with pytest.raises(ValueError, match="own id"):
        draft(questions=[QUESTION, QUESTION])


def test_characters_the_database_cannot_hold_are_dropped() -> None:
    assert draft(title="En\x00gin\ud800eer").title == "Engineer"
