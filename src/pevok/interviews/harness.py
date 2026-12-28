"""One text interview at a saved turn. No global state or provider dependencies."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict
from pydantic.dataclasses import dataclass as checked
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.core.text import visible
from pevok.db.query import Query
from pevok.db.tables import Event
from pevok.interviews.conductor import Plan, PlanQuestion, Progress
from pevok.interviews.follow_up import MAX_LENGTH, Exchange, Focus
from pevok.interviews.question_checks import normalized, private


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


class ApprovedArea(PlanQuestion):
    """An immutable copy of one area of the invitation."""

    model_config = ConfigDict(frozen=True)


CUES = {
    "evidence": "Judge the evidence only. Ignore grammar and hesitation. If the requested "
    "evidence is clear, move on. Otherwise ask briefly for one missing detail.",
    "check_claim": "If needed, ask how they checked the result.",
    "ownership": "If unclear, ask which step they took themselves.",
    "tradeoff": "If relevant, ask why they chose this approach.",
}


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

    def before_model(self, notes: Sequence[Hint] = ()) -> Focus:
        """Keep the approved probe in ask_about. Expose no IDs or other areas."""
        current = next(q for q in self.areas if q.id == self.question_id)
        cues = tuple(CUES[h.kind] for h in self.accept(notes) if h.kind in CUES)
        return Focus(**current.model_dump(), private_hints=cues)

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

    def before_question(self, words: str) -> str | None:
        """Return a safe reason code. The conductor owns the fallback."""
        key = normalized(words)
        if not key or len(words) > MAX_LENGTH or "\x00" in words:
            return "format"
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
            asked[turn] = Turn(turn, data["question_id"], data["text"])
            hooks.append("question_shown")
        elif event.kind == "answer":
            question = asked.get(turn)
            if (
                question
                and question.question_id == data["question_id"]
                and question.answer_seq is None
            ):
                asked[turn] = Turn(
                    turn, question.question_id, question.asked, event.seq, data["text"]
                )
                hooks.append("answer_saved")
        elif event.kind in ("finished", "time_up", "passed", "skipped", "not_asked"):
            hooks.append(event.kind)
    left = max(0.0, plan.seconds - progress.used)
    hints = []
    current = plan.questions[progress.question] if progress.question >= 0 else None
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
    )


async def notebook(db: AsyncSession, uid: UUID, plan: Plan, progress: Progress) -> Notebook:
    # At most 50 areas x 4 turns, with a question and one terminal event per turn.
    history = await (
        Query(Event)
        .filter(
            interview_id=uid,
            kind__in=[
                "question",
                "answer",
                "finished",
                "time_up",
                "passed",
                "skipped",
                "not_asked",
            ],
        )
        .order_by("seq")
        .list(db, limit=500)
    )
    return replay(uid, plan, progress, history)
