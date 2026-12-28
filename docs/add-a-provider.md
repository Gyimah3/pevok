# Adding a provider

For developers. To connect an AI that Pevok already knows, see [connecting an AI](ai.md).

## An AI provider

A server that speaks the OpenAI format needs no code: use [your own AI server](ai.md#your-own-ai-server).

For another company, first check that LangChain's `init_chat_model` knows it and that it supports structured output. A new library is a new dependency, so ask first. Then:

1. Add one row to `PROVIDERS` in `src/pevok/providers/chat.py`: LangChain's name for it, the name shown in Settings, the setting it needs, the Python package, its official address, and the variables its library would read another address from. If one of those is set, Pevok warns at the start that it has no effect.

   ```python
   "mistralai": Provider(
       "Mistral",
       "MISTRAL_API_KEY",
       "langchain_mistralai",
       "https://api.mistral.ai/v1",
       ("MISTRAL_BASE_URL",),
   ),
   ```

2. Add a case to `_only_what_we_ask` in the same file. It must make the library ask once, follow no redirect, and use that address whatever is set on the server. `tests/unit/test_connections.py` checks this for every row of the table, with a server on your own computer. If its replies have a form of their own, add it to `reply_from` there.

3. Add an optional extra to `pyproject.toml`, with a version range like the others. Then run `uv lock` and `make setup`.

   ```toml
   mistralai = ["langchain-mistralai"]
   ```

4. Add the name candidates see to `COMPANIES` in `web/src/whoReads.ts`, such as `mistralai: "Mistral"`, and a case to `web/src/whoReads.test.ts`. Without it they see the short name. If it runs on your own computer, handle it like `ollama` there.
5. Add its key, commented out, to `.env.example`, and a row to the table in [connecting an AI](ai.md#the-providers).
6. Check that **Test** names its failures well. `src/pevok/providers/trouble.py` sorts errors by their status and code. It uses their text only where a candidate's own words cannot fool it.
7. Read the questions it writes for made-up answers: `uv run python scripts/compare_harness.py mistralai:model-name`. It says so before it can cost money.

Every name in that table is one that candidates agree to. Do not add a second name for a company that is already there.

## A speech provider

**No real speech provider is included.** Nothing in Pevok speaks or listens yet, and Settings has no speech choice. What exists is the shape a provider must fit, and the tests for it. A new one is used once the live call is built.

### The shape

Both are in `src/pevok/providers/speech.py`. Ears turn sound into words. A voice turns words into sound.

```python
class Ears(Protocol):
    @property
    def can(self) -> CanHear: ...  # languages, while_speaking

    def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]: ...

    async def close(self) -> None: ...


class Voice(Protocol):
    @property
    def can(self) -> CanSpeak: ...  # languages, rate

    def speak(self, text: str, language: str) -> AsyncGenerator[bytes]: ...

    async def close(self) -> None: ...
```

- Sound is 16-bit mono, lowest byte first, without a file header.
- Ears receive 16,000 samples a second. A voice states its own rate.
- Languages are two-letter codes, such as `en`.
- `Heard(text, final)`: while `final` is false, the words may still change, and the next result replaces them. An empty final result takes them back.
- `while_speaking` says whether words appear before the person stops.
- Ears finish soon after the sound ends.
- One call of `listen` or `speak` is one conversation with the provider. Several can run at the same time.
- Stopping either one must stop the provider's work too. Use `try` and `finally`.
- `close` lets go of what the conversations share, such as a line to the provider that stays open. If there is nothing, it does nothing. Whoever opened the plug calls it once, after the last conversation. `hear` and `say` never call it.

Nothing says yet that a person has finished their turn. That comes with the live call.

The rest of Pevok is to call `hear` and `say`, never a provider. They:

- refuse an unknown language before anything is sent,
- keep samples whole,
- keep words already heard when ears fail,
- give up on a voice that makes no sound for 8 seconds. Empty pieces are not sound, and the listener's own time does not count,
- give up on ears that give nothing new for 8 seconds after the sound has ended. The words heard so far are settled, then comes a `TimeoutError`. A person may be silent for as long as they like.

### Interrupting

To interrupt a voice, cancel the task that waits for its next piece. This also works for ears.

```python
async def play() -> None:
    async for piece in say(voice, text, "en"):
        await send(piece)


playing = asyncio.create_task(play())
...
playing.cancel()  # The candidate starts to talk.
```

If the code that reads the pieces wants to stop by itself, it closes what `say` gave it with `aclose()`, between two pieces. Python refuses `aclose()` while another task waits for a piece.

### A voice, as an example

This voice beeps once for every word. Save it as `src/pevok/providers/beep.py`:

```python
"""A voice that beeps once for every word. It shows the shape, and needs nothing."""

import asyncio
from collections.abc import AsyncGenerator

from pevok.providers.speech import CanSpeak

RATE = 16_000
BEEP = (b"\x00\x20" * 16 + b"\x00\xe0" * 16) * 50  # A tenth of a second at 500 Hz.
GAP = bytes(1_600)  # A twentieth of a second of silence.


class BeepVoice:
    can = CanSpeak(languages=frozenset({"en"}), rate=RATE)

    async def speak(self, text: str, language: str) -> AsyncGenerator[bytes]:
        for _ in text.split():
            yield BEEP + GAP
            await asyncio.sleep(0)  # A real provider waits for the network here.

    async def close(self) -> None:
        pass  # Nothing is shared between conversations.
```

And its test, as `tests/unit/test_beep.py`:

```python
from pevok.providers.beep import BeepVoice
from tests.unit.speech_rules import voice_rules


async def test_the_beep_voice_follows_the_rules() -> None:
    await voice_rules(BeepVoice())
```

```sh
uv run pytest tests/unit/test_beep.py
```

### Ears, as an example

Most providers want the sound and give the words at the same time, over one line. So one task sends while `listen` receives, and both are cleaned up in `finally`. `Line` stands for the provider here: its "sound" is the words themselves. Save this as `src/pevok/providers/line.py`:

```python
"""Ears that send sound and receive words at the same time, over a pretend line."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator

from pevok.providers.speech import CanHear, Heard


class Line:
    """Put your provider's connection here."""

    def __init__(self) -> None:
        self._words = ""
        self._heard: asyncio.Queue[Heard | None] = asyncio.Queue()

    async def send(self, piece: bytes) -> None:
        self._words += piece.replace(b"\0", b"").decode()
        self._heard.put_nowait(Heard(self._words, final=False))

    async def finish(self) -> None:
        """Says that the sound has ended."""
        self._heard.put_nowait(Heard(self._words, final=True))
        self._heard.put_nowait(None)

    async def receive(self) -> Heard | None:
        return await self._heard.get()

    async def close(self) -> None:
        pass  # A real line hangs up here, so the provider stops working.


class LineEars:
    can = CanHear(languages=frozenset({"en"}), while_speaking=True)

    async def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]:
        line = Line()
        sending = asyncio.create_task(_send(sound, line))
        try:
            while (heard := await line.receive()) is not None:
                yield heard
            await sending  # Raises here if the sound broke.
        finally:  # Also when the candidate leaves in the middle.
            sending.cancel()
            await asyncio.gather(sending, return_exceptions=True)
            await line.close()

    async def close(self) -> None:
        pass  # Every conversation has its own line, so nothing is shared.


async def _send(sound: AsyncIterator[bytes], line: Line) -> None:
    try:
        async for piece in sound:
            await line.send(piece)
    finally:
        await line.finish()  # Or `receive` would wait for ever.
```

And its test, as `tests/unit/test_line.py`:

```python
from pevok.providers.line import LineEars
from tests.unit.pretend_speech import PretendVoice
from tests.unit.speech_rules import ears_rules, spoken


async def test_the_line_ears_follow_the_rules() -> None:
    await ears_rules(LineEars(), await spoken(PretendVoice()), ["bug", "learn"])
```

Real ears are tested with a short recording and the words said in it, in small letters. Record yourself, never a candidate. `MyEars` stands for your class:

```python
import wave

from tests.unit.speech_rules import ears_rules


async def test_my_ears_follow_the_rules() -> None:
    with wave.open("tests/unit/bug.wav") as file:  # 16,000 samples a second, 16-bit, mono.
        sound = [piece for piece in iter(lambda: file.readframes(1_600), b"")]
    await ears_rules(MyEars(), sound, ["fixed", "bug"])
```

### The rules your provider must pass

They are in `tests/unit/speech_rules.py`, and use English.

A voice:

- states `en`, and a rate from 8,000 to 48,000,
- sends two sentences in more than one piece,
- can speak twice at the same time,
- stops within a second when closed or cancelled, and can speak again,
- leaves no task running after that, and none at all after `close`.

Ears:

- hear the expected words, and finish within 8 seconds after the sound has ended,
- settle every result by the end,
- give words early, if they say `while_speaking`,
- give nothing for no sound,
- stop within a second when closed or cancelled,
- leave no task running after that, and none at all after `close`.

The rules close your plug at the end. They see the tasks it leaves on this computer, but not inside your provider. Also test that stopping really stops it there.

`providers` may use no other part of Pevok. A new library is a new dependency, so ask first, and add it as an optional extra in `pyproject.toml`. The tests in this repository must not call a paid service. Use a pretend connection there.
