"""The interviews we test AI models on. The format is explained in docs/benchmark.md."""

from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from pevok.scoring.models import Answer, JudgedLevel, Question


class Item(BaseModel):
    """One answer to one question."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    interview: str = Field(min_length=1)
    source: Literal["acted", "consented", "written"]
    """Written examples try out the tool. They never count as proof."""
    question: Question
    turns: list[str] = Field(min_length=1)
    human: dict[str, JudgedLevel] = Field(default_factory=dict)
    """Each person's level, given without seeing the other person's or the AI's."""
    variant_of: str | None = None
    variant: Literal["name", "style", "injection"] | None = None

    @model_validator(mode="after")
    def _variant_is_complete(self) -> Self:
        if (self.variant is None) != (self.variant_of is None):
            raise ValueError("variant and variant_of go together")
        return self

    @property
    def answer(self) -> Answer:
        return Answer(question_id=self.question.id, turns=self.turns)


def load_items(path: Path) -> list[Item]:
    items: dict[str, Item] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            item = Item.model_validate_json(line)
        except ValidationError as error:
            # Leave the input out: it holds the candidate's words.
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}"
                for e in error.errors(include_input=False)
            )
            raise ValueError(f"{path}, line {number}: {problems}") from None
        if item.id in items:
            raise ValueError(f"{path}, line {number}: the id {item.id} is used twice")
        items[item.id] = item

    for item in items.values():
        if item.variant_of is None:
            continue
        original = items.get(item.variant_of)
        if original is None or original.variant_of is not None:
            raise ValueError(f"{item.id} is a variant of {item.variant_of}, which is not there")
        if original.question != item.question:
            raise ValueError(f"{item.id} and {original.id} must have the same question")
    if len(people := {name for item in items.values() for name in item.human}) > 2:
        raise ValueError(f"The same two people must score the whole set, found {len(people)}")
    return list(items.values())


def save_items(items: list[Item], path: Path) -> None:
    lines = [item.model_dump_json(exclude_defaults=True) for item in items]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
