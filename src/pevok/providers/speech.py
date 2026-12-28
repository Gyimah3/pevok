"""Ears turn sound into words. A voice turns words into sound.

Every provider, local or paid, fits the same two shapes. The rest of Pevok calls `hear` and `say`,
never a provider directly, so the rules below hold for all of them.

Sound is always 16-bit mono, lowest byte first, without a file header.
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass
from typing import NamedTuple, Protocol

HEARING_RATE = 16_000
"""Samples a second that ears receive."""
SAMPLE_BYTES = 2
WAIT = 8.0
"""The longest silence from a voice before we give up on it."""


class UnknownLanguage(ValueError):
    pass


class Heard(NamedTuple):
    text: str
    final: bool
    """False while the words may still change. The next one then replaces them."""


@dataclass(frozen=True)
class CanHear:
    languages: frozenset[str]
    """Two-letter codes, such as en."""
    while_speaking: bool
    """Whether words appear before the person stops."""


@dataclass(frozen=True)
class CanSpeak:
    languages: frozenset[str]
    rate: int
    """Samples a second in the sound it makes."""


class Ears(Protocol):
    @property
    def can(self) -> CanHear: ...

    def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]:
        """Ends soon after the sound ends. Closing it must stop the provider too."""
        ...


class Voice(Protocol):
    @property
    def can(self) -> CanSpeak: ...

    def speak(self, text: str, language: str) -> AsyncGenerator[bytes]:
        """Gives the first piece as early as it can. Closing it must stop the provider too."""
        ...


async def hear(ears: Ears, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]:
    """What someone says, as they say it. Words already heard survive a failure."""
    if language not in ears.can.languages:
        raise UnknownLanguage(language)
    open_words = ""
    async with aclosing(ears.listen(sound, language)) as parts:
        try:
            async for part in parts:
                text = " ".join(part.text.split())
                if text:
                    open_words = "" if part.final else text
                    yield Heard(text, part.final)
        except Exception:
            if open_words:
                yield Heard(open_words, final=True)
            raise
    if open_words:
        yield Heard(open_words, final=True)


async def say(voice: Voice, text: str, language: str, wait: float = WAIT) -> AsyncGenerator[bytes]:
    """The words as sound, in pieces of whole samples. Close it to stop at once."""
    if language not in voice.can.languages:
        raise UnknownLanguage(language)
    left, silent = b"", True
    async with aclosing(voice.speak(text, language)) as pieces:
        while True:
            try:
                async with asyncio.timeout(wait):
                    piece = await anext(pieces)
            except StopAsyncIteration:
                break
            left += piece
            whole = len(left) - len(left) % SAMPLE_BYTES
            if whole:
                silent = False
                yield left[:whole]
                left = left[whole:]
    if silent:
        raise ValueError("The voice made no sound")
