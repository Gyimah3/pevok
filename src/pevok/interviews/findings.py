"""What the report says about each thing the employer asked for. Never a score."""

from collections import defaultdict
from collections.abc import Collection, Sequence
from typing import Literal

from pydantic import BaseModel

from pevok.db.tables import Event
from pevok.interviews.conductor import Plan
from pevok.interviews.harness import numbered
from pevok.interviews.important import chosen
from pevok.interviews.report import conversation


class Finding(BaseModel):
    question: str
    point: str
    state: Literal["evidence", "not_enough", "not_asked", "checking", "not_checked"]
    """`not_asked`: we could have asked and did not, so it never counts against them.
    `not_checked`: they answered, but no AI read it."""
    words: str = ""
    """The evidence, or else the answer that comes closest."""
    important: bool = False
    """Whether it is one of the few things the report shows first."""
    part: int | None = None
    """Which part of the question's conversation has these words, counted from 0."""
    start: int = 0
    end: int = 0
    then: str = ""
    """What they said when we went deeper. It may weaken the evidence, so a person sees both."""
    related: bool = False
    """They did not know, so these words answer an easier question. Never proof."""


def last_unread(plan: Plan, events: Sequence[Event]) -> set[int]:
    """The turn of the last answer to each question, if no AI read it.

    A reading covers every earlier answer to the same question.
    """
    question = {e.data["turn"]: e.data["question_id"] for e in events if e.kind == "question"}
    last = {e.data["question_id"]: e.data["turn"] for e in events if e.kind == "answer"}
    read = {question.get(e.data["turn"]): e.data["turn"] for e in events if e.kind == "lead_review"}
    wanted = {q.id for q in plan.questions}
    return {turn for q, turn in last.items() if q in wanted and read.get(q, 0) < turn}


def findings(plan: Plan, events: Sequence[Event], reading: Collection[int]) -> list[Finding]:
    """`reading` are the turns an AI will still read."""
    question = {e.data["turn"]: e.data for e in events if e.kind == "question"}
    answers = {e.data["turn"]: e for e in events if e.kind == "answer"}
    text = {e.seq: e.data["text"] for e in answers.values()}
    reviews = defaultdict(list)
    for e in events:
        if e.kind == "lead_review" and e.data["turn"] in question:
            reviews[question[e.data["turn"]]["question_id"]].append(e.data)
    unread = {question[t]["question_id"]: t for t in last_unread(plan, events)}

    first = {(i.question, i.point) for i in chosen(plan.important, plan.questions)}
    found = []
    for q, said in zip(plan.questions, conversation(plan, events), strict=True):
        turns = [t for t, shown in question.items() if shown["question_id"] == q.id]
        answered = [t for t in turns if t in answers]
        proof: dict[int, dict[str, int]] = {}
        probe: dict[int, int] = {}
        for e in events:
            # Asked without an AI. It may not have been shown, like below.
            if e.kind == "prepared_asked" and e.data["turn"] + 1 in turns:
                probe[e.data["asked"]] = e.data["turn"] + 1
        for review in reviews[q.id]:
            proof |= {p["point"]: p for p in review["covered"]}
            # The interview may have ended before the follow-up was shown.
            if review["asked"] is not None and review["turn"] + 1 in turns:
                probe[review["asked"]] = review["turn"] + 1
        could_ask_more = len(turns) - 1 < q.max_follow_ups
        for n, point in numbered(q).items():
            finding = Finding(question=q.id, point=point, state="not_asked")
            finding.important = (q.id, point) in first
            if n in proof:
                finding.state = "evidence"
                seq = proof[n]["answer_seq"]
                finding.part = next(
                    (i for i, t in enumerate(turns) if t in answers and answers[t].seq == seq), None
                )
                finding.start, finding.end = proof[n]["start"], proof[n]["end"]
                finding.words = text.get(seq, "")[finding.start : finding.end]
                more = answers.get(probe.get(n, 0))
                if more and more.seq > seq:
                    finding.then = more.data["text"]
            elif q.id in unread:
                finding.state = "checking" if unread[q.id] in reading else "not_checked"
            elif said.state in ("passed", "time_up"):
                finding.state = "not_enough"
            elif answered and (n in probe or not could_ask_more):
                finding.state = "not_enough"
                closest = probe[n] if probe.get(n) in answers else answered[0]
                finding.part, finding.words = turns.index(closest), answers[closest].data["text"]
                finding.end = len(finding.words)
                finding.related = question[closest].get("easier", False)
            found.append(finding)
    return found
