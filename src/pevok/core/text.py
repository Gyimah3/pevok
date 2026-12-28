import unicodedata
from typing import Annotated, Any

from pydantic import BeforeValidator


def visible(text: str) -> str:
    """Drops invisible characters, which can hide instructions from human readers."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def storable(text: Any) -> Any:
    """Drops what the database cannot hold: null characters and halves of a character."""
    if not isinstance(text, str):
        return text
    return "".join(c for c in text if c != "\0" and not "\ud800" <= c <= "\udfff")


Storable = Annotated[str, BeforeValidator(storable)]
