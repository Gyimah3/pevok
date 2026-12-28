"""What every voice and every pair of ears must do, whoever makes them.

A new speech plug is ready when these pass for it. See docs/ai.md.
"""

import asyncio
from collections.abc import AsyncIterator

from pevok.providers.speech import Ears, Heard, Voice, hear, say

TEXT = "Tell me about a bug you fixed. What did you learn?"


async def pieces(sound: list[bytes]) -> AsyncIterator[bytes]:
    for piece in sound:
        yield piece


async def spoken(voice: Voice) -> list[bytes]:
    return [piece async for piece in say(voice, TEXT, "en")]


async def voice_rules(voice: Voice) -> None:
    assert "en" in voice.can.languages
    assert 8_000 <= voice.can.rate <= 48_000
    sound = await spoken(voice)
    assert len(sound) > 1, "Sound must come in pieces, so it can start early and stop at once"
    assert all(piece and len(piece) % 2 == 0 for piece in sound)

    # Two candidates at once never hear each other's questions.
    first, second = await asyncio.gather(spoken(voice), spoken(voice))
    assert first and second

    # Interrupted: it stops quickly, and can speak again.
    talking = say(voice, TEXT * 20, "en")
    await anext(talking)
    async with asyncio.timeout(1):
        await talking.aclose()
    assert await spoken(voice)


async def ears_rules(ears: Ears, sound: list[bytes], words: list[str]) -> None:
    """`sound` is someone saying `words`, as 16-bit mono at 16,000 samples a second."""
    heard = [part async for part in hear(ears, pieces(sound), "en")]
    said = " ".join(part.text for part in heard if part.final).lower()
    assert all(word in said for word in words)
    assert heard[-1].final, "Everything heard must be settled by the end"
    if ears.can.while_speaking:
        assert any(not part.final for part in heard)

    assert [part async for part in hear(ears, pieces([]), "en")] == []

    # The candidate leaves in the middle.
    listening = hear(ears, pieces(sound), "en")
    first: Heard = await anext(listening)
    assert first.text
    async with asyncio.timeout(1):
        await listening.aclose()
