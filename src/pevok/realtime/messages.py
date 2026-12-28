"""What the browser and the server may say to each other. See docs/live-connection.md."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter


def _storable(text: str) -> str:
    if "\x00" in text:
        raise ValueError("Text may not contain a null character")
    return text


Id = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_storable)]
Text = Annotated[str, Field(min_length=1, max_length=20_000), AfterValidator(_storable)]


class _Message(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Hello(_Message):
    type: Literal["hello"]
    key: str = Field(min_length=1, max_length=200, repr=False)
    after: int = Field(ge=0, lt=2**31)
    """The last event number the browser already has."""


class Start(_Message):
    """The candidate is ready for the first question."""

    type: Literal["start"]


class PassOn(_Message):
    """The candidate leaves this question."""

    type: Literal["pass"]
    turn: int


class End(_Message):
    """The candidate stops the interview early."""

    type: Literal["end"]


class SendAnswer(_Message):
    type: Literal["answer"]
    message_id: Id
    turn: int = Field(ge=1, lt=2**31)
    """The turn of the question event being answered."""
    text: Text


class NowTyping(_Message):
    """Words that are not sent yet. Shown to a watcher, and never saved."""

    type: Literal["typing"]
    turn: int = Field(ge=1, lt=2**31)
    text: str = Field(max_length=20_000, repr=False)


class Watch(_Message):
    """An employer's first message: which interview they want to watch."""

    type: Literal["watch"]
    interview: UUID


FromCandidate: TypeAdapter[Start | SendAnswer | PassOn | End | NowTyping] = TypeAdapter(
    Annotated[Start | SendAnswer | PassOn | End | NowTyping, Field(discriminator="type")]
)
