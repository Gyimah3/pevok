"""What a watcher sees is worked out from the saved record alone."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pevok.db.tables import Event
from pevok.interviews.conductor import Plan, Progress
from pevok.interviews.follow_up import Covered, LeadDecision
from pevok.interviews.harness import replay
from pevok.interviews.watch import shown_so_far

UID = uuid4()
PLAN = Plan.model_validate(
    {
        "title": "Engineer",
        "company": "Acme",
        "seconds": 600,
        "questions": [
            {"id": "q1", "text": "What broke?", "looking_for": "The cause\nThe fix", "seconds": 60},
            {"id": "q2", "text": "Who helped?", "looking_for": "Their own part", "seconds": 60},
        ],
    }
)


def record(*events: tuple[str, dict[str, Any]], uid: UUID = UID) -> list[Event]:
    return [
        Event(interview_id=uid, seq=n, kind=kind, data=data, audience="employer")
        for n, (kind, data) in enumerate(events, 1)
    ]


ASKED = ("question", {"turn": 1, "number": 1, "question_id": "q1", "text": "What broke?"})
SAID = ("answer", {"turn": 1, "question_id": "q1", "text": "A cable was loose."})
HINT = ("hint", {"question_id": "q1", "text": "Who told them", "by": "boss@example.com"})


def thinking() -> Progress:
    return Progress(status="thinking", turn=1, question=0, asked_at=datetime.now(UTC))


def test_a_hint_is_asked_first_and_keeps_the_other_numbers() -> None:
    before = replay(UID, PLAN, thinking(), record(ASKED, SAID)).points()
    book = replay(UID, PLAN, thinking(), record(ASKED, HINT, SAID))
    assert list(book.points().values()) == ["Who told them", "The cause", "The fix"]
    assert before.items() <= book.points().items()
    first = next(iter(book.points()))
    reply = LeadDecision(
        points=[Covered(n=n, ask=f"Question for {n}?") for n in book.points()],
    )
    review = book.review(reply)
    assert review.words == f"Question for {first}?"


def test_a_hint_ends_with_its_question() -> None:
    later = Progress(status="thinking", turn=2, question=1)
    events = record(
        ASKED,
        HINT,
        SAID,
        ("question", {"turn": 2, "number": 2, "question_id": "q2", "text": "Who helped?"}),
    )
    assert list(replay(UID, PLAN, later, events).points().values()) == ["Their own part"]


def test_what_they_have_shown_comes_from_their_own_words() -> None:
    proof = {"point": 1, "answer_seq": 2, "start": 2, "end": 17}
    events = record(ASKED, SAID, ("lead_review", {"turn": 1, "asked": 2, "covered": [proof]}))
    first, second = shown_so_far(PLAN, events)
    assert [(p.text, p.state, p.words) for p in first.points] == [
        ("The cause", "shown", "cable was loose"),
        ("The fix", "asked", ""),
    ]
    assert [p.state for p in second.points] == ["not_yet"]


def test_what_became_of_a_hint() -> None:
    def state(*more: tuple[str, dict[str, Any]]) -> str:
        return shown_so_far(PLAN, record(ASKED, HINT, SAID, *more))[0].hints[0].state

    number = next(iter(replay(UID, PLAN, thinking(), record(ASKED, HINT, SAID)).points()))
    proof = {"point": number, "answer_seq": 3, "start": 0, "end": 7}
    moved_on = ("question", {"turn": 2, "number": 2, "question_id": "q2", "text": "Who helped?"})
    assert state() == "waiting"
    assert state(("lead_review", {"turn": 1, "asked": number, "covered": []})) == "asked"
    assert state(("lead_review", {"turn": 1, "asked": None, "covered": [proof]})) == "answered"
    assert state(moved_on) == "not_used"
