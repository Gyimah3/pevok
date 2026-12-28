import asyncio
from collections.abc import AsyncGenerator, AsyncIterator

import pytest

from pevok.providers.speech import CanHear, CanSpeak, Heard, UnknownLanguage, hear, say
from tests.unit.pretend_speech import ENGLISH, PretendEars, PretendVoice
from tests.unit.speech_rules import TEXT, ears_rules, pieces, spoken, voice_rules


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


async def test_leaving_stops_the_provider_at_once() -> None:
    voice, ears = PretendVoice(), PretendEars()
    talking = say(voice, TEXT, "en")
    await anext(talking)
    await talking.aclose()
    listening = hear(ears, pieces([b"one ", b"two "]), "en")
    await anext(listening)
    await listening.aclose()
    assert voice.stopped and ears.stopped


class Odd:
    """Cuts the sound in places that split a sample in two, as networks do."""

    can = CanSpeak(languages=ENGLISH, rate=24_000)

    def __init__(self, *sound: bytes | float) -> None:
        self.sound = sound

    async def speak(self, text: str, language: str) -> AsyncGenerator[bytes]:
        for piece in self.sound:
            if isinstance(piece, bytes):
                yield piece
            else:
                await asyncio.sleep(piece)


async def test_a_split_sample_is_put_back_together() -> None:
    """Half a sample out of place turns the whole rest of the speech into noise."""
    found = [p async for p in say(Odd(b"a", b"bcd", b"", b"efg"), "x", "en")]
    assert found == [b"abcd", b"ef"]


async def test_a_voice_that_goes_quiet_is_given_up() -> None:
    talking = say(Odd(b"ab", 5.0), "x", "en", wait=0.05)
    assert await anext(talking) == b"ab"
    with pytest.raises(TimeoutError):
        await anext(talking)


async def test_a_slow_listener_is_not_the_voices_fault() -> None:
    talking = say(Odd(b"ab", b"cd"), "x", "en", wait=0.05)
    await anext(talking)
    await asyncio.sleep(0.1)
    assert await anext(talking) == b"cd"


async def test_a_voice_with_no_sound_is_a_failure() -> None:
    with pytest.raises(ValueError, match="no sound"):
        await anext(say(Odd(b""), "x", "en"))


class Breaks:
    can = CanHear(languages=ENGLISH, while_speaking=True)

    def __init__(self, error: Exception | None) -> None:
        self.error = error

    async def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]:
        yield Heard("  ", final=False)
        yield Heard("I  fixed", final=False)
        if self.error:
            raise self.error


async def test_words_already_heard_are_never_lost() -> None:
    heard = [h async for h in hear(Breaks(None), pieces([]), "en")]
    assert heard == [Heard("I fixed", False), Heard("I fixed", True)]

    kept: list[Heard] = []
    with pytest.raises(ConnectionError):
        async for h in hear(Breaks(ConnectionError()), pieces([]), "en"):
            kept.append(h)
    assert kept[-1] == Heard("I fixed", True)
