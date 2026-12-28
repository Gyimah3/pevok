from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from pevok.db.tables import Event
from pevok.interviews.report import Said, conversation
from tests.integration.helpers import plan

START = datetime(2026, 12, 28, 9, tzinfo=UTC)


def events(*rows: tuple[str, dict[str, Any]]) -> list[Event]:
    return [
        Event(
            interview_id=uuid4(),
            seq=n,
            kind=kind,
            data=data,
            audience="candidate",
            created_at=START + timedelta(seconds=n),
        )
        for n, (kind, data) in enumerate(rows, start=1)
    ]


def asked(turn: int, question: str, text: str, follow_up: bool = False) -> tuple[str, Any]:
    return "question", {
        "turn": turn,
        "question_id": question,
        "text": text,
        "follow_up": follow_up,
    }


def answer(turn: int, question: str, text: str) -> tuple[str, Any]:
    return "answer", {"turn": turn, "question_id": question, "text": text}


def test_answers_and_follow_ups_are_kept_together() -> None:
    found = conversation(
        plan({}, {}),
        events(
            asked(1, "q1", "Question 1?"),
            answer(1, "q1", "A shop"),
            asked(2, "q1", "Which shop?", True),
            answer(2, "q1", "A small one"),
            asked(3, "q2", "Question 2?"),
        ),
    )
    first, second = found
    assert (first.text, first.looking_for, first.state) == (
        "Question 1?",
        "secret aim 1",
        "answered",
    )
    assert first.said == [
        Said(asked="Question 1?", answer="A shop", follow_up=False),
        Said(asked="Which shop?", answer="A small one", follow_up=True),
    ]
    assert (second.state, second.said) == (
        "open",
        [Said(asked="Question 2?", answer=None, follow_up=False)],
    )


def test_why_a_question_has_no_answer() -> None:
    found = conversation(
        plan({}, {}, {}, {}, {}),
        events(
            asked(1, "q1", "Question 1?"),
            ("passed", {"question_id": "q1"}),
            asked(2, "q2", "Question 2?"),
            ("time_up", {"question_id": "q2"}),
            ("skipped", {"question_id": "q3"}),
            ("not_asked", {"question_id": "q4"}),
        ),
    )
    assert [q.state for q in found] == ["passed", "time_up", "skipped", "not_asked", "waiting"]


def test_leaving_a_follow_up_keeps_the_answer() -> None:
    rows = events(
        asked(1, "q1", "Question 1?"),
        answer(1, "q1", "A shop"),
        asked(2, "q1", "Which shop?", True),
        ("passed", {"question_id": "q1"}),
    )
    assert conversation(plan({}), rows)[0].state == "answered"
