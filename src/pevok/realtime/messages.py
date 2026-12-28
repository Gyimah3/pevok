"""What the browser and the server may say to each other. See docs/live-connection.md."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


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


class SendAnswer(_Message):
    type: Literal["answer"]
    message_id: Id
    question_id: Id
    text: Text
