"""What an employer reads after an interview. Only the words, with no score."""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel

from pevok.db.tables import Event
from pevok.interviews.conductor import Plan

State = Literal["answered", "passed", "time_up", "skipped", "not_asked", "open", "waiting"]
"""`skipped` and `not_asked` were our choice, to save time. `passed` was the candidate's."""


class Said(BaseModel):
    asked: str
    answer: str | None
    follow_up: bool


class QuestionReport(BaseModel):
    id: str
    text: str
    looking_for: str
    state: State = "waiting"
    said: list[Said] = []


def conversation(plan: Plan, events: Sequence[Event]) -> list[QuestionReport]:
    found = {
        q.id: QuestionReport(id=q.id, text=q.text, looking_for=q.looking_for)
        for q in plan.questions
    }
    turns: dict[int, Said] = {}
    for event in events:
        question = found.get(event.data.get("question_id", ""))
        if question is None:
            continue
        match event.kind:
            case "question":
                said = Said(
                    asked=event.data["text"], answer=None, follow_up=event.data["follow_up"]
                )
                turns[event.data["turn"]] = said
                question.said = [*question.said, said]
                if question.state != "answered":
                    question.state = "open"
            case "answer":
                turns[event.data["turn"]].answer = event.data["text"]
                question.state = "answered"
            case "passed" | "time_up" | "skipped" | "not_asked" as why:
                # Leaving a follow-up does not undo the answer before it.
                if question.state != "answered":
                    question.state = why
    return list(found.values())
