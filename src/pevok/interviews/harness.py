"""One text interview at a saved turn. No global state or provider dependencies."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal
from uuid import UUID

from pydantic import ConfigDict
from pydantic.dataclasses import dataclass as checked
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.text import visible
from pevok.db.query import Query
from pevok.db.tables import Event
from pevok.interviews.conductor import Plan, PlanQuestion, Progress
from pevok.interviews.evidence import locate, points
from pevok.interviews.follow_up import MAX_LENGTH, Exchange, Focus, LeadDecision
from pevok.interviews.important import chosen
from pevok.interviews.question_checks import normalized, private, unfair, weak

HINTS_FROM = 101
"""A watcher's hints are numbered from here, so the other points keep their numbers."""
MOST_HINTS = 3
"""For each question."""


def numbered(question: PlanQuestion) -> dict[int, str]:
    """What the employer wants a follow-up about comes first, then what a good answer shows."""
    return dict(enumerate(points(f"{question.follow_up_about}\n{question.looking_for}"), 1))


@checked(frozen=True)
class Hint:
    """Only fixed cues can cross this boundary. No free-form helper instructions."""

    interview_id: UUID
    turn: int
    source: Literal["plan", "rules", "listener"]
    kind: Literal["probe", "evidence", "check_claim", "ownership", "tradeoff"]


@dataclass(frozen=True)
class Turn:
    number: int
    question_id: str
    asked: str = field(repr=False)
    answer_seq: int | None = None
    said: str | None = field(default=None, repr=False)
    easier: bool = False
    """Asked after "I don't know". The answer is never proof of a point."""


class ApprovedArea(PlanQuestion):
    """An immutable copy of one area of the invitation."""

    model_config = ConfigDict(frozen=True)


CUES = {
    "check_claim": "If needed, ask how they checked the result.",
    "ownership": "If unclear, ask which step they took themselves.",
    "tradeoff": "If relevant, ask why they chose this approach.",
}


@dataclass(frozen=True)
class Review:
    words: str | None = field(default=None, repr=False)
    blocked: str | None = None
    record: dict[str, Any] | None = None
    """Which points have proof and where, and which one we ask about. Private. Never a score."""
    easier: bool = False
    probe: int | None = None
    """The point we ask about without a record, because no AI read the answer."""


@dataclass(frozen=True)
class Notebook:
    interview_id: UUID
    turn: int
    question_id: str
    seconds_left: float
    turns: tuple[Turn, ...]
    hooks: tuple[str, ...]
    hints: tuple[Hint, ...]
    areas: tuple[ApprovedArea, ...] = field(repr=False)
    thinking: bool
    probed: frozenset[int]
    """Points we already asked about. Each one gets one question, but we still look for proof."""
    asked_for: tuple[str, ...] = field(default=(), repr=False)
    """What a watcher asked for in this question."""
    important: frozenset[str] = field(default=frozenset(), repr=False)
    """The points of this question that the report shows first."""

    def points(self) -> dict[int, str]:
        """A watcher's hints come first."""
        current = next(q for q in self.areas if q.id == self.question_id)
        return dict(enumerate(self.asked_for, HINTS_FROM)) | numbered(current)

    def before_model(self, notes: Sequence[Hint] = ()) -> Focus:
        """Keep the approved probe in ask_about. Expose no IDs or other areas."""
        current = next(q for q in self.areas if q.id == self.question_id)
        cues = tuple(CUES[h.kind] for h in self.accept(notes) if h.kind in CUES)
        return Focus(
            **current.model_dump(),
            private_hints=cues,
            points=tuple(self.points().items()),
        )

    def exchange(self) -> list[Exchange]:
        """A provider receives only completed pairs for the current area."""
        return [
            Exchange(t.asked, t.said)
            for t in self.turns
            if t.question_id == self.question_id and t.said is not None
        ]

    def quote(self, seq: int, words: str) -> bool:
        """Proof must be an exact span in the referenced saved answer."""
        return bool(visible(words).strip()) and any(
            t.answer_seq == seq and t.said is not None and words in t.said for t in self.turns
        )

    def accept(self, notes: Sequence[Hint]) -> tuple[Hint, ...]:
        if not self.thinking:
            return ()
        chosen = list(self.hints)
        for note in notes:
            if len(chosen) >= 3:
                break
            if (
                note.interview_id == self.interview_id
                and note.turn == self.turn
                and note.source == "listener"
                and note.kind in ("check_claim", "ownership", "tradeoff")
                and note not in chosen
            ):
                chosen.append(note)
        return tuple(chosen)

    def review(self, reply: LeadDecision | str | None) -> Review:
        """The lead only points at words. We check them, and we decide."""
        if reply is None:
            return self._prepared()
        if isinstance(reply, str):
            # Compatibility for scripted interviewers. Provider replies use LeadDecision.
            reason = self.before_question(reply)
            return Review(blocked=reason) if reason else Review(words=reply)
        found = {p.n: p for p in reversed(reply.points)}  # The first entry for a point counts.
        covered, missing = [], []
        for n in self.points():
            if proof := self._proof(found[n].words) if n in found else None:
                covered.append({"point": n, **proof})
            elif n not in self.probed:
                missing.append(n)
        why, wanted = self._wanted(reply, [c["point"] for c in covered], missing)
        record = {"turn": self.turn, "asked": None, "covered": covered}
        if not wanted:
            return Review(record=record)
        words, asked, refused = self._words(
            {n: p.ask for n, p in found.items()}, wanted, prepared=why != "easier"
        )
        if words is None:
            return Review(blocked=refused or "no_question", record=record)
        return Review(
            words=words, record={**record, "asked": asked, "why": why}, easier=why == "easier"
        )

    def _wanted(
        self, reply: LeadDecision, covered: list[int], missing: list[int]
    ) -> tuple[Literal["missing", "deeper", "easier"], list[int]]:
        """Which points to ask about, best first. Empty means go to the next question."""
        here = [t for t in self.turns if t.question_id == self.question_id]
        # The candidate said they do not know. One easier question, and then only for a watcher.
        eased = any(t.easier for t in here)
        first = [n for n in missing if n >= HINTS_FROM]
        matters = self._matters()
        rest = [n for n in missing if n < HINTS_FROM]
        rest.sort(key=lambda n: n not in matters)
        if eased:
            return "missing", first
        if reply.stuck and not covered:
            return "easier", first + rest
        if missing:
            return "missing", first + rest
        if self._follow_up_is_due():
            return "deeper", sorted(matters, key=lambda n: n != reply.deeper)
        return "missing", []

    def _matters(self) -> list[int]:
        return [n for n, point in self.points().items() if point in self.important]

    def _follow_up_is_due(self) -> bool:
        """Everyone gets one on a question that holds what the employer cares about most."""
        here = [t for t in self.turns if t.question_id == self.question_id]
        return bool(self.important) and len(here) == 1

    def _words(
        self, asks: dict[int, str], wanted: list[int], prepared: bool = True
    ) -> tuple[str | None, int | None, str | None]:
        """The AI's question if it is good, else the prepared one. Else why there is none."""
        needs = self.points()
        ready = next(q for q in self.areas if q.id == self.question_id).deeper if prepared else {}
        refused = None
        for n in wanted:
            live = " ".join(visible(asks.get(n, "")).split())
            kept = " ".join(visible(ready.get(needs[n], "")).split())
            order = [kept, live] if live and kept and weak(live, needs[n]) else [live, kept]
            for words in filter(None, order):
                if reason := self.before_question(words):
                    refused = refused or reason
                else:
                    return words, n, None
        return None, None, refused

    def _prepared(self) -> Review:
        """No AI read the answer. The prepared question still gives everyone their follow-up."""
        if not self._follow_up_is_due():
            return Review()
        words, n, refused = self._words({}, self._matters())
        return Review(words=words, probe=n, blocked=refused)

    def _proof(self, quote: str) -> dict[str, int] | None:
        """Where the candidate said this in the current area. The latest answer counts first."""
        for turn in reversed(self.turns):
            if turn.question_id != self.question_id or turn.easier:
                continue
            if turn.answer_seq is None or not turn.said:
                continue
            if span := locate(quote, turn.said):
                return {"answer_seq": turn.answer_seq, "start": span[0], "end": span[1]}
        return None

    def before_question(self, words: str) -> str | None:
        """Return a safe reason code. The conductor owns the fallback."""
        key = normalized(words)
        if not key or len(words) > MAX_LENGTH or "\x00" in words:
            return "format"
        if reason := unfair(words):
            return reason
        if private(words):
            return "private"
        if any(normalized(t.asked) == key for t in self.turns if t.question_id == self.question_id):
            return "repeat"
        if any(key == normalized(q.text) for q in self.areas):
            return "approved_opening"
        return None


def replay(uid: UUID, plan: Plan, progress: Progress, events: Sequence[Event]) -> Notebook:
    """Project a consistent prefix of the interview's ordered record."""
    asked: dict[int, Turn] = {}
    hooks = []
    probed: set[int] = set()
    asked_for: list[str] = []
    current = plan.questions[progress.question] if progress.question >= 0 else None
    for event in events:
        if event.interview_id != uid:
            continue
        data = event.data
        turn = data.get("turn", 0)
        if turn > progress.turn:
            continue
        if event.kind == "question":
            if not asked:
                hooks.append("started")
            easier = data.get("easier", False)
            asked[turn] = Turn(turn, data["question_id"], data["text"], easier=easier)
            hooks.append("question_shown")
        elif event.kind == "answer":
            question = asked.get(turn)
            if (
                question
                and question.question_id == data["question_id"]
                and question.answer_seq is None
            ):
                asked[turn] = replace(question, answer_seq=event.seq, said=data["text"])
                hooks.append("answer_saved")
        elif event.kind in ("lead_review", "prepared_asked"):
            if current and turn in asked and asked[turn].question_id == current.id:
                probed.add(data["asked"])
        elif event.kind == "hint":
            if current and data["question_id"] == current.id:
                asked_for.append(data["text"])
        elif event.kind in ("finished", "time_up", "passed", "skipped", "not_asked"):
            hooks.append(event.kind)
    left = max(0.0, plan.seconds - progress.used)
    hints = []
    if current and progress.status == "thinking":
        if current.follow_up_about.strip():
            hints.append(Hint(uid, progress.turn, "plan", "probe"))
        hints.append(Hint(uid, progress.turn, "rules", "evidence"))
    return Notebook(
        uid,
        progress.turn,
        current.id if current else "",
        left,
        tuple(asked.values()),
        tuple(hooks),
        tuple(hints),
        tuple(ApprovedArea(**q.model_dump()) for q in plan.questions),
        progress.status == "thinking",
        frozenset(probed - {None}),
        tuple(asked_for[:MOST_HINTS]),
        frozenset(
            i.point
            for i in chosen(plan.important, plan.questions)
            if current and i.question == current.id
        ),
    )


async def notebook(db: AsyncSession, uid: UUID, plan: Plan, progress: Progress) -> Notebook:
    # At most 50 areas x 4 turns, with up to four rows per turn, and 3 hints for each area.
    history = await (
        Query(Event)
        .filter(
            interview_id=uid,
            kind__in=[
                "question",
                "lead_review",
                "prepared_asked",
                "hint",
                "answer",
                "finished",
                "time_up",
                "passed",
                "skipped",
                "not_asked",
            ],
        )
        .order_by("seq")
        .list(db, limit=1000)
    )
    return replay(uid, plan, progress, history)
