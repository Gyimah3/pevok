"""Ears turn sound into words. A voice turns words into sound.

Every provider, local or paid, fits the same two shapes. The rest of Pevok calls `hear` and `say`,
never a provider directly, so the rules below hold for all of them.

To interrupt either one, cancel the task that waits for its next piece. Between two pieces, close it
with `aclose`. Both stop the provider at once.

Sound is always 16-bit mono, lowest byte first, without a file header.
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass
from typing import Protocol

HEARING_RATE = 16_000
"""Samples a second that ears receive."""
SAMPLE_BYTES = 2
WAIT = 8.0
"""How long a voice may make no sound, or ears may give nothing new once the sound has ended."""


class UnknownLanguage(ValueError):
    pass


@dataclass(frozen=True)
class Heard:
    text: str
    """Empty only to take back words that were not final."""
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
    """One plug serves many conversations. Whoever opened it closes it, once, after the last one."""

    @property
    def can(self) -> CanHear: ...

    def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]:
        """One conversation with the provider. Ends soon after the sound ends.

        Closing or cancelling it must stop the provider too.
        """
        ...

    async def close(self) -> None:
        """Lets go of what the conversations share, such as an open line. Often nothing."""
        ...


class Voice(Protocol):
    """One plug serves many conversations. Whoever opened it closes it, once, after the last one."""

    @property
    def can(self) -> CanSpeak: ...

    def speak(self, text: str, language: str) -> AsyncGenerator[bytes]:
        """One conversation with the provider. Gives the first piece as early as it can.

        Closing or cancelling it must stop the provider too.
        """
        ...

    async def close(self) -> None:
        """Lets go of what the conversations share, such as an open line. Often nothing."""
        ...


async def hear(
    ears: Ears, sound: AsyncIterator[bytes], language: str, wait: float = WAIT
) -> AsyncGenerator[Heard]:
    """What someone says, as they say it. Words already heard survive a failure.

    The person may be silent for as long as they like. Once their sound has ended, ears that give
    nothing new for `wait` seconds are given up with a TimeoutError.
    """
    if language not in ears.can.languages:
        raise UnknownLanguage(language)
    passed_on = _PassedOn(sound, wait)
    open_words = ""
    try:
        async with aclosing(ears.listen(passed_on.pieces(), language)) as parts:
            while True:
                async with passed_on.time_limit():
                    part = await _next_change(parts, open_words)
                if part is None:
                    break
                open_words = "" if part.final else part.text
                yield part
    except Exception:
        if open_words:
            yield Heard(open_words, final=True)
        raise
    finally:
        await passed_on.close()
    if open_words:
        yield Heard(open_words, final=True)


async def _next_change(parts: AsyncIterator[Heard], open_words: str) -> Heard | None:
    """Skips empty and repeated guesses. None at the end."""
    async for part in parts:
        text = " ".join(part.text.split())
        if (text or open_words) if part.final else text not in ("", open_words):
            return Heard(text, part.final)
    return None


class _PassedOn:
    """Passes the sound on to the ears, and starts the clock when the person's sound has ended.

    It reads ahead, so it notices the end even when the ears have stopped reading.
    """

    def __init__(self, sound: AsyncIterator[bytes], wait: float) -> None:
        self._sound = sound
        self._wait = wait
        self._ahead: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._ended = False
        self._limit: asyncio.Timeout | None = None
        self._reading = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for piece in self._sound:
                self._ahead.put_nowait(piece)
        finally:
            self._ahead.put_nowait(None)
            self._ended = True
            self._restart_clock()

    async def pieces(self) -> AsyncIterator[bytes]:
        while (piece := await self._ahead.get()) is not None:
            self._restart_clock()  # Ears that still read are still working.
            yield piece
        await self._reading  # Raises here if the sound itself broke.

    @asynccontextmanager
    async def time_limit(self) -> AsyncIterator[None]:
        """For one wait. It has no end while the person's sound still comes."""
        async with asyncio.timeout(self._wait if self._ended else None) as self._limit:
            try:
                yield
            finally:
                self._limit = None

    def _restart_clock(self) -> None:
        if self._ended and self._limit and not self._limit.expired():
            self._limit.reschedule(asyncio.get_running_loop().time() + self._wait)

    async def close(self) -> None:
        self._reading.cancel()
        await asyncio.gather(self._reading, return_exceptions=True)


async def say(voice: Voice, text: str, language: str, wait: float = WAIT) -> AsyncGenerator[bytes]:
    """The words as sound, in pieces of whole samples.

    When the person interrupts, cancel the task that waits for the next piece.
    """
    if language not in voice.can.languages:
        raise UnknownLanguage(language)
    left, silent = b"", True
    async with aclosing(voice.speak(text, language)) as pieces:
        while True:
            async with asyncio.timeout(wait):  # Only our own waiting counts, not the listener's.
                piece = await _next_sound(pieces)
            if not piece:
                break
            left += piece
            whole = len(left) - len(left) % SAMPLE_BYTES
            if whole:
                silent = False
                yield left[:whole]
                left = left[whole:]
    if silent:
        raise ValueError("The voice made no sound")


async def _next_sound(pieces: AsyncIterator[bytes]) -> bytes:
    """Skips empty pieces, which only keep the line open. Nothing at the end."""
    async for piece in pieces:
        if piece:
            return piece
    return b""
