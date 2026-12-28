"""What every voice and every pair of ears must do, whoever makes them.

A new speech plug is ready when these pass for it. They close the plug at the end.
See docs/add-a-provider.md.
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator

from pevok.providers.speech import WAIT, Ears, Voice, hear, say

TEXT = "Tell me about a bug you fixed. What did you learn?"


async def pieces(sound: list[bytes]) -> AsyncIterator[bytes]:
    for piece in sound:
        yield piece


async def then_silence(sound: list[bytes]) -> AsyncIterator[bytes]:
    """The person stops talking, but stays."""
    for piece in sound:
        yield piece
    await asyncio.Event().wait()


async def spoken(voice: Voice) -> list[bytes]:
    return [piece async for piece in say(voice, TEXT, "en")]


async def voice_rules(voice: Voice) -> None:
    assert "en" in voice.can.languages
    assert 8_000 <= voice.can.rate <= 48_000
    at_first = asyncio.all_tasks()
    sound = await spoken(voice)
    assert len(sound) > 1, "Sound must come in pieces, so it can start early and stop at once"
    assert all(piece and len(piece) % 2 == 0 for piece in sound)

    # Two candidates at once never hear each other's questions.
    first, second = await asyncio.gather(spoken(voice), spoken(voice))
    assert first and second

    idle = asyncio.all_tasks()
    for stop in (_close, _cancel):
        talking = say(voice, TEXT * 20, "en")
        await anext(talking)
        await stop(talking)
        await _nothing_runs_but(idle)
        assert await spoken(voice), "It must be able to speak again"

    async with asyncio.timeout(1):
        await voice.close()
    await _nothing_runs_but(at_first)


async def ears_rules(ears: Ears, sound: list[bytes], words: list[str], wait: float = WAIT) -> None:
    """`sound` is someone saying `words`, as 16-bit mono at 16,000 samples a second."""
    at_first = asyncio.all_tasks()
    # This also fails if the ears do not finish after the sound has ended.
    heard = [part async for part in hear(ears, pieces(sound), "en", wait)]
    said = " ".join(part.text for part in heard if part.final).lower()
    assert all(word in said for word in words)
    assert heard[-1].final, "Everything heard must be settled by the end"
    if ears.can.while_speaking:
        assert any(not part.final for part in heard)

    assert [part async for part in hear(ears, pieces([]), "en", wait)] == []

    # The candidate leaves in the middle.
    idle = asyncio.all_tasks()
    for stop in (_close, _cancel):
        staying = then_silence(sound) if ears.can.while_speaking else pieces(sound)
        listening = hear(ears, staying, "en", wait)
        assert (await anext(listening)).text
        await stop(listening)
        await _nothing_runs_but(idle)

    async with asyncio.timeout(1):
        await ears.close()
    await _nothing_runs_but(at_first)


async def _close[T](working: AsyncGenerator[T]) -> None:
    async with asyncio.timeout(1):
        await working.aclose()


async def _cancel[T](working: AsyncGenerator[T]) -> None:
    """Stops it while someone waits for the next piece. That is how a candidate interrupts."""

    async def wait_for_more() -> None:
        async for _ in working:
            pass

    waiting = asyncio.create_task(wait_for_more())
    await asyncio.sleep(0)
    if waiting.cancel():  # Otherwise it had already finished.
        async with asyncio.timeout(1):
            await asyncio.wait({waiting})
        assert waiting.cancelled(), "Being cancelled must not be swallowed"


async def _nothing_runs_but(allowed: set[asyncio.Task[object]]) -> None:
    """What a plug leaves running in the background goes on costing money."""
    left = asyncio.all_tasks() - allowed
    if left:
        _, running = await asyncio.wait(left, timeout=1)
        assert not running, f"Still running after it was stopped: {running}"
