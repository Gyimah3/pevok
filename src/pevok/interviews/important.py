"""The few things a report shows first. Everything else stays inside its question."""

from collections.abc import Sequence
from typing import Protocol

from pevok.interviews.conductor import MOST_IMPORTANT, Important
from pevok.interviews.evidence import MOST_POINTS, points


class Asked(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def looking_for(self) -> str: ...
    @property
    def required(self) -> bool: ...


def suggested(questions: Sequence[Asked]) -> list[Important]:
    """The first point of each question, must-ask questions before the others.

    The AI that writes an interview puts the most important point first, and people tend to.
    """
    listed = [(points(q.looking_for), q) for q in questions]
    ranked = [
        Important(question=q.id, point=found[place])
        for place in range(MOST_POINTS)
        for required in (True, False)
        for found, q in listed
        if q.required is required and place < len(found)
    ]
    return _in_order(ranked[:MOST_IMPORTANT], questions)


def chosen(picked: Sequence[Important] | None, questions: Sequence[Asked]) -> list[Important]:
    """What the employer chose and did not change since. Otherwise what we suggest."""
    return _in_order(picked or [], questions) or suggested(questions)


def _in_order(picked: Sequence[Important], questions: Sequence[Asked]) -> list[Important]:
    wanted = {(i.question, i.point) for i in picked}
    return [
        Important(question=q.id, point=point)
        for q in questions
        for point in points(q.looking_for)
        if (q.id, point) in wanted
    ]
