import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import FrozenInstanceError

import pytest

from pevok.providers.speech import Heard, UnknownLanguage, hear, say
from tests.unit.pretend_speech import PretendEars, PretendVoice
from tests.unit.speech_rules import TEXT, ears_rules, pieces, spoken, then_silence, voice_rules


async def test_the_pretend_voice_follows_the_rules() -> None:
    await voice_rules(PretendVoice())


async def test_the_pretend_ears_follow_the_rules() -> None:
    await ears_rules(PretendEars(), await spoken(PretendVoice()), ["bug", "learn"])


async def test_what_is_spoken_is_heard() -> None:
    heard = [h async for h in hear(PretendEars(), say(PretendVoice(), TEXT, "en"), "en")]
    assert [h.text for h in heard if h.final] == [
        "Tell me about a bug you fixed.",
        "What did you learn?",
    ]


async def test_a_language_it_does_not_know_is_refused_before_any_sound() -> None:
    with pytest.raises(UnknownLanguage):
        await anext(say(PretendVoice(), "Bonjour", "fr"))
    with pytest.raises(UnknownLanguage):
        await anext(hear(PretendEars(), pieces([b"ab"]), "fr"))


async def test_closing_between_pieces_stops_the_provider_at_once() -> None:
    voice, ears = PretendVoice(), PretendEars()
    talking = say(voice, TEXT, "en")
    await anext(talking)
    await talking.aclose()
    listening = hear(ears, pieces([b"one ", b"two "]), "en")
    await anext(listening)
    await listening.aclose()
    assert voice.stopped and ears.stopped


class Odd(PretendVoice):
    """Says exactly these pieces, and rests for this many seconds in between."""

    def __init__(self, *sound: bytes | float) -> None:
        super().__init__()
        self.sound = sound

    async def speak(self, text: str, language: str) -> AsyncGenerator[bytes]:
        try:
            for piece in self.sound:
                if isinstance(piece, bytes):
                    yield piece
                else:
                    await asyncio.sleep(piece)
        finally:
            self.stopped = True


async def test_cancelling_the_one_who_waits_stops_the_provider_at_once() -> None:
    """A candidate interrupts while the voice is still making the next piece."""
    voice, ears = Odd(b"ab", 60.0), PretendEars()
    for working, plug in (
        (say(voice, "x", "en"), voice),
        (hear(ears, then_silence([b"one "]), "en"), ears),
    ):
        await anext(working)
        waiting = asyncio.ensure_future(anext(working))
        await asyncio.sleep(0)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        assert plug.stopped


async def test_a_plug_that_goes_on_in_the_background_breaks_the_rules() -> None:
    class Leaves(PretendVoice):
        async def speak(self, text: str, language: str) -> AsyncGenerator[bytes]:
            async for piece in super().speak(text, language):
                yield piece
                if len(text) > len(TEXT):
                    self.left = asyncio.create_task(asyncio.sleep(60))

    with pytest.raises(AssertionError, match="Still running"):
        await voice_rules(Leaves())


async def test_a_split_sample_is_put_back_together() -> None:
    """Half a sample out of place turns the whole rest of the speech into noise."""
    found = [p async for p in say(Odd(b"a", b"bcd", b"", b"efg"), "x", "en")]
    assert found == [b"abcd", b"ef"]


async def test_a_voice_that_goes_quiet_is_given_up() -> None:
    talking = say(Odd(b"ab", 5.0), "x", "en", wait=0.05)
    assert await anext(talking) == b"ab"
    with pytest.raises(TimeoutError):
        await anext(talking)


async def test_empty_pieces_are_not_sound() -> None:
    """Some providers send them to keep the line open."""
    voice = Odd(b"ab", *([0.02, b""] * 50), b"cd")
    talking = say(voice, "x", "en", wait=0.1)
    await anext(talking)
    with pytest.raises(TimeoutError):
        await anext(talking)
    assert voice.stopped


async def test_a_slow_listener_is_not_the_voices_fault() -> None:
    talking = say(Odd(b"ab", b"cd"), "x", "en", wait=0.05)
    await anext(talking)
    await asyncio.sleep(0.1)
    assert await anext(talking) == b"cd"


async def test_a_voice_with_no_sound_is_a_failure() -> None:
    with pytest.raises(ValueError, match="no sound"):
        await anext(say(Odd(b""), "x", "en"))


class Hears(PretendEars):
    """Gives exactly these results, whatever it hears. A number is a rest, an error is raised."""

    def __init__(self, *results: Heard | float | Exception) -> None:
        super().__init__()
        self.results = results

    async def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]:
        try:
            for result in self.results:
                if isinstance(result, Heard):
                    yield result
                elif isinstance(result, Exception):
                    raise result
                else:
                    await asyncio.sleep(result)
        finally:
            self.stopped = True


GUESS, SETTLED = Heard("I fixed", final=False), Heard("I fixed", final=True)


async def test_words_already_heard_are_never_lost() -> None:
    ears = Hears(Heard("  ", False), Heard("I  fixed", False))
    assert [h async for h in hear(ears, pieces([]), "en")] == [GUESS, SETTLED]

    kept: list[Heard] = []
    with pytest.raises(ConnectionError):
        async for h in hear(Hears(GUESS, ConnectionError()), pieces([]), "en"):
            kept.append(h)
    assert kept == [GUESS, SETTLED]


async def test_a_guess_that_was_taken_back_is_not_settled() -> None:
    ears = Hears(Heard("um", False), Heard("", True), Heard("", True))
    heard = [h async for h in hear(ears, pieces([]), "en")]
    assert heard == [Heard("um", False), Heard("", True)]


@pytest.mark.parametrize(
    "ears",
    [
        Hears(GUESS, 60.0),
        Hears(GUESS, *([0.02, GUESS, Heard("", False)] * 50)),
    ],
    ids=["silent", "repeating"],
)
async def test_ears_that_never_finish_are_given_up(ears: Hears) -> None:
    kept: list[Heard] = []
    with pytest.raises(TimeoutError):
        async for h in hear(ears, pieces([b"ab"]), "en", wait=0.1):
            kept.append(h)
    assert kept == [GUESS, SETTLED]
    assert ears.stopped


async def test_ears_wait_as_long_as_the_person_does() -> None:
    async def thinking() -> AsyncIterator[bytes]:
        yield b"one "
        await asyncio.sleep(0.3)
        yield b"two."

    heard = [h async for h in hear(PretendEars(), thinking(), "en", wait=0.2)]
    assert heard[-1] == Heard("one two.", True)


async def test_ears_that_still_read_are_not_given_up() -> None:
    """A recording arrives all at once, and may take a while to hear."""

    class Slow(PretendEars):
        async def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]:
            async for _ in sound:
                await asyncio.sleep(0.05)
            yield SETTLED

    listening = hear(Slow(), pieces([b"ab"] * 10), "en", wait=0.3)
    assert [h async for h in listening] == [SETTLED]


async def test_a_slow_reader_is_not_the_ears_fault() -> None:
    listening = hear(Hears(GUESS, 0.02, SETTLED), pieces([]), "en", wait=0.3)
    await anext(listening)
    await asyncio.sleep(0.4)
    assert await anext(listening) == SETTLED


async def test_a_fault_in_the_sound_reaches_the_ears() -> None:
    async def unplugged() -> AsyncIterator[bytes]:
        yield b"one "
        raise ConnectionResetError

    kept: list[Heard] = []
    with pytest.raises(ConnectionResetError):
        async for h in hear(PretendEars(), unplugged(), "en"):
            kept.append(h)
    assert kept == [Heard("one", False), Heard("one", True)]


async def test_the_rules_find_ears_that_never_finish() -> None:
    with pytest.raises(TimeoutError):
        await ears_rules(Hears(GUESS, 60.0), [b"ab"], [], wait=0.05)


async def test_the_rules_close_the_plug() -> None:
    voice, ears = PretendVoice(), PretendEars()
    await voice_rules(voice)
    await ears_rules(ears, [b"one ", b"two."], ["two"])
    assert voice.closed and ears.closed


def test_what_was_heard_cannot_be_changed() -> None:
    with pytest.raises(FrozenInstanceError):
        GUESS.text = "I broke"  # type: ignore[misc]
