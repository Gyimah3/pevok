from uuid import uuid4

import pytest

from pevok.db.tables import Event
from pevok.interviews.conductor import Plan, PlanQuestion, Progress
from pevok.interviews.follow_up import LeadDecision
from pevok.interviews.harness import replay


def decision(gap, question, quote=""):
    return LeadDecision(evidence=quote, missing=gap, question=question)


def example(answer):
    uid = uuid4()
    q = PlanQuestion(
        id="a",
        text="Tell me about a fix.",
        looking_for="Cause, personal action and verification",
        seconds=60,
    )
    plan = Plan(title="Engineer", company="Example", seconds=180, questions=[q])
    history = [
        Event(interview_id=uid, seq=i, kind=k, data=dict(turn=1, question_id=q.id, text=text))
        for i, (k, text) in enumerate([("question", q.text), ("answer", answer)], 1)
    ]
    return replay(uid, plan, Progress(question=0, turn=1, status="thinking"), history)


@pytest.mark.parametrize(
    "text",
    [
        "I fixed a missing index. I measured p95 going from 4 s to 1 s.",
        "Um, missing index. I, um, added it. Measured p95 from 4 s to 1 s.",
        "Missing index. I add. I check p95 from 4 s to 1 s.",
    ],
)
def test_same_evidence_cannot_be_probed_for_the_same_measurement(text):
    book = example(text)
    result = book.review(
        decision("verification", "How did you verify the improvement?", "4 s to 1 s")
    )
    assert result.blocked == "measurement_present"


@pytest.mark.parametrize(
    ("gap", "question", "reason"),
    [
        ("action", "What did you do, and how did you verify it?", "multiple"),
        ("and", "How did you verify it?", "outside_plan"),
        ("act", "How did you verify it?", "outside_plan"),
        ("action", "The rubric says personal action. What did you do?", "disclosure"),
    ],
)
def test_only_one_meaningful_gap_and_no_hidden_notes(gap, question, reason):
    assert example("It improved.").review(decision(gap, question)).blocked == reason


def test_number_alone_is_not_proof_and_time_comparisons_need_context():
    for words in ("80% faster", "I worked from 9 to 5", "I checked shifts from 9 to 5 today"):
        question = "How did you verify it?"
        assert example(words).review(decision("verification", question)).words == question
