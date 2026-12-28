# Connecting an AI

Pevok uses an AI for one thing in an interview: the words of a follow-up question. Without one, candidates get only your questions.

There are two steps. On the server, set what the AI needs and restart Pevok. Then open **Settings, AI** and press **Choose** beside **Main AI**: pick a provider, type the model's name, press **Test**, then **Save**.

Settings offers only the providers that are set up. The others are listed under **Connect another provider**, with the setting each one needs.

Keys and server addresses are set on the server only. They are never typed into a page.

## Where the settings go

| How you run Pevok | File | After a change |
|---|---|---|
| Docker ([installing](install.md)) | `install/ai.env`, which you make yourself | run `./install/start.sh` again |
| From the code | `.env` | restart the server, and the worker if you run one |

With Docker, AI settings belong in `install/ai.env`. In `install/.env` they never reach Pevok.

## The providers

| Provider in Settings | Written as | What to set |
|---|---|---|
| Anthropic | `anthropic:model-name` | `ANTHROPIC_API_KEY` |
| OpenAI | `openai:model-name` | `OPENAI_API_KEY` |
| OpenRouter | `openrouter:model-name` | `OPENROUTER_API_KEY` |
| Google | `google_genai:model-name` | `GOOGLE_API_KEY` |
| Ollama, on your own computer | `ollama:model-name` | no key |
| Your own AI server | `own:model-name` | `PEVOK_OWN_AI_URL`, and `PEVOK_OWN_AI_KEY` if it needs one |

Use the model name exactly as the provider writes it. The model must be able to reply in a form we ask for, called structured output. **Test** tells you if it cannot.

`PEVOK_MODEL`, such as `PEVOK_MODEL=ollama:some-model`, sets the main AI until you choose one in Settings. From then on, Settings wins, also when you turn the AI off. The backup and the limit are set in Settings only.

## An AI company

Put its key in the settings file:

```sh
OPENAI_API_KEY=your-key
```

The company charges you for what you use. OpenRouter passes requests on to other companies, and candidates are told only "OpenRouter".

## Ollama

Install [Ollama](https://ollama.com), pull a model, and choose **Ollama** with that model's name. There is no key. Settings offers it even when Ollama is not running, so press **Test**.

Pevok looks for Ollama on the same computer. If it is somewhere else, set its address:

```sh
OLLAMA_HOST=http://192.168.1.20:11434
```

**Candidates are told that your company runs this model.** Pevok does not check where `OLLAMA_HOST` points. So use it only for machines your company controls, and do not choose a model that Ollama runs in its cloud.

## Your own AI server

This is any server that speaks the OpenAI chat format, such as vLLM, LM Studio or a company's gateway. It must also support `response_format` with a JSON schema.

Two settings connect it. For a server on another machine that needs a key:

```sh
PEVOK_OWN_AI_URL=https://ai.example.com/v1
PEVOK_OWN_AI_KEY=your-key
```

For LM Studio on the computer that runs Pevok from the code, one is enough:

```sh
PEVOK_OWN_AI_URL=http://127.0.0.1:1234/v1
```

- Write the full address, starting with `http://` or `https://`. It usually ends in `/v1`.
- Do not put a user name or password in the address. Pevok will not start.
- Pevok never sends your OpenAI key to this server.
- With `http://`, answers cross the network unencrypted. Use `https://` for another machine.

Then choose **Your own AI server** and type the model's name as the server knows it.

## When Pevok runs in Docker

Inside the container, `127.0.0.1` is the container itself. A server on the computer that runs Docker is called `host.docker.internal`. In `install/ai.env`:

```sh
PEVOK_OWN_AI_URL=http://host.docker.internal:1234/v1
OLLAMA_HOST=http://host.docker.internal:11434
```

Set only the line you need.

Docker Desktop, on a Mac or Windows, knows this name already. **On Linux it usually does not**, and `install/compose.yaml` does not add it. Make `install/compose.override.yaml`, which Docker reads by itself:

```yaml
services:
  app:
    extra_hosts: ["host.docker.internal:host-gateway"]
```

On Linux the AI server must also listen on an address the container can reach, not only on `127.0.0.1`. For Ollama, that is a setting of the Ollama program itself. Use a firewall so the rest of the network cannot reach it.

## Main AI and backup

You can choose a backup in Settings once there is a main AI. It is optional.

- Pevok asks the main AI first. If that fails, it asks the backup.
- Pevok asks two times at most for one follow-up, and waits up to 20 seconds each time. A backup does not make candidates wait longer.
- Without a backup, the main AI is asked a second time. Not if the key or the model is wrong, or the money has run out.
- A model that fails 3 times in a row is left alone for 60 seconds. A reply in the wrong form does not count towards this. Each server process keeps its own count.
- If nothing works, the interview goes on without a follow-up.

The libraries that connect to some providers also send a failed request again by themselves. This happens inside the 20 seconds. Pevok counts it as one request, but your provider may see more.

To turn the AI off, press **Change** beside **Main AI**, then **Turn Off**. This stops the backup too. A backup has a **Remove** button in the same place.

## What candidates agree to

Before the interview, candidates are told which companies may read their answers: the main one, and the one that may take over. For example: "My answers are sent to OpenAI. If it is not working, they are sent to Google instead."

- Answers go only to companies the candidate agreed to. A backup added later gets nothing from them.
- If none of the agreed companies is chosen any more, that candidate gets no follow-ups.
- Changing the model but not the company needs no new agreement.
- Your own server is known by its host name. A new host name needs a new agreement. A new path or port does not.
- Ollama, and your own server at a private address, are described as "an AI model run by the company".

A private address is a name without a dot, a name ending in `.local` or `.internal`, or a number starting with `127.`, `10.`, `192.168.` or `172.16.` to `172.31.`. Pevok goes by the address alone. If such an address leads to someone else's service, tell candidates yourself.

The AI receives the question, what you are looking for, what to ask about, and what the candidate said to that question. It is not given their name or email, but they may say them in an answer.

## The monthly limit

Providers charge by tokens, which are pieces of words. Under **Settings, AI** you see this month's tokens, and can set the most tokens a month with **Set Limit**. The smallest limit is 1,000. Months follow UTC.

- At the limit, interviews go on without follow-ups until next month, or until you raise it.
- Requests already on their way still finish, including the backup's. So a month can end a little over the limit.
- **Test** counts too, and is refused at the limit.
- If a provider does not say how much was used, Pevok estimates it from the number of letters.

This is not a money limit. Prices differ, so also set one in your provider's own account.

## What Test says

**Test** asks the model for one follow-up about a made-up answer. It can cost a little. It changes no setting, so you can test a model before you save it. Pevok never shows the provider's own error text, which can hold a key.

| It says | What to do |
|---|---|
| It works. It wrote a follow-up in … seconds | Nothing. Save it |
| This server has no key for that AI yet | Set what the table above names, restart Pevok, try again |
| This month's AI limit is used up | Raise the limit, or wait for next month |
| The provider refused the key | Check the key on the server and that it may use this model, then restart. It also appears when Pevok could not set the connection up |
| The provider does not know this model | Check the spelling. For your own server, also check the address: a missing `/v1` often looks like this |
| The account at the provider has no credit left | Add credit at the provider |
| The provider is busy or has a fault | Wait a minute and try again |
| No answer in time | Check that the AI is running and the address is right. In Docker, see above. A slow model may need more than the 20 seconds allowed |
| This model answered, but not in the form we need | Choose a model or server that supports structured output |
| The AI did not work, and did not say why | Try another model, and read your AI server's own log |

## For developers: add a speech provider

**No real speech provider is included.** Nothing in Pevok speaks or listens yet, and Settings has no speech choice. What exists is the shape a provider must fit, and the tests for it. A new one is used once the live call is built.

### The shape

Both are in `src/pevok/providers/speech.py`. Ears turn sound into words. A voice turns words into sound.

```python
class Ears(Protocol):
    @property
    def can(self) -> CanHear: ...  # languages, while_speaking

    def listen(self, sound: AsyncIterator[bytes], language: str) -> AsyncGenerator[Heard]: ...


class Voice(Protocol):
    @property
    def can(self) -> CanSpeak: ...  # languages, rate

    def speak(self, text: str, language: str) -> AsyncGenerator[bytes]: ...
```

- Sound is 16-bit mono, lowest byte first, without a file header.
- Ears receive 16,000 samples a second. A voice states its own rate.
- Languages are two-letter codes, such as `en`.
- `Heard(text, final)`: while `final` is false, the words may still change, and the next result replaces them.
- `while_speaking` says whether words appear before the person stops.
- Ears finish soon after the sound ends.
- Closing either one must stop the provider's work too. Use `try` and `finally`.

The rest of Pevok is to call `hear` and `say`, never a provider. They refuse an unknown language before anything is sent, keep samples whole, keep words already heard when ears fail, and give up on a voice that is silent for 8 seconds. They do not yet give up on silent ears.

### An example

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

Ears are tested with a short recording and the words said in it, in small letters. Record yourself, never a candidate. `MyEars` stands for your class:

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
- stops within a second when closed, and can speak again.

Ears:

- hear the expected words, and every result is settled by the end,
- give words early, if they say `while_speaking`,
- give nothing for no sound,
- stop within a second when closed.

These cannot see inside your provider. Also test that closing really stops it there.

`providers` may use no other part of Pevok. A new library is a new dependency, so ask first, and add it as an optional extra in `pyproject.toml`. The tests in this repository must not call a paid service. Use a pretend connection there.

## For developers: add an AI provider

A server that speaks the OpenAI format needs no code: use **Your own AI server**.

For another company, first check that LangChain's `init_chat_model` knows it and that it supports structured output. A new library is a new dependency, so ask first. Then:

1. Add one row to `PROVIDERS` in `src/pevok/providers/chat.py`: LangChain's name for it, the name shown in Settings, the setting it needs, and the Python package.

   ```python
   "mistralai": Provider("Mistral", "MISTRAL_API_KEY", "langchain_mistralai"),
   ```

2. Add an optional extra to `pyproject.toml`, with a version range like the others. Then run `uv lock` and `make setup`.

   ```toml
   mistralai = ["langchain-mistralai"]
   ```

3. Add the name candidates see to `COMPANIES` in `web/src/whoReads.ts`, such as `mistralai: "Mistral"`, and a case to `web/src/whoReads.test.ts`. Without it they see the short name. If it runs on your own computer, handle it like `ollama` there.
4. Add its key, commented out, to `.env.example`, and a row to the table above.
5. Check that **Test** names its failures well. `src/pevok/providers/trouble.py` sorts errors mostly by their status code.

Every name in that table is one that candidates agree to. Do not add a second name for a company that is already there.
