"""Speech without a speech model: the "sound" is the words themselves, so tests can read it."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator

from pevok.providers.speech import CanHear, CanSpeak, Heard

ENGLISH = frozenset({"en"})


class PretendVoice:
    can = CanSpeak(languages=ENGLISH, rate=16_000)

    def __init__(self) -> None:
        self.stopped = False
        self.closed = False

    async def speak(self, text: str, language: str) -> AsyncGenerator[bytes]:
        try:
            for word in text.split():
                spoken = f"{word} ".encode()
                yield spoken + b"\0" * (len(spoken) % 2)
                await asyncio.sleep(0)
        finally:
            self.stopped = True

    async def close(self) -> None:
        self.closed = True


class PretendEars:
    can = CanHear(languages=ENGLISH, while_speaking=True)

    def __init__(self) -> None:
        self.stopped = False
        self.closed = False

    async def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]:
        """A full stop ends a sentence."""
        now = ""
        try:
            async for piece in sound:
                now += piece.replace(b"\0", b"").decode()
                ended = now.rstrip().endswith(".")
                yield Heard(now, final=ended)
                now = "" if ended else now
            if now:
                yield Heard(now, final=True)
        finally:
            self.stopped = True

    async def close(self) -> None:
        self.closed = True
