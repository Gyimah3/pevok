# Connecting an AI

In an interview, the AI does one job: it points at the candidate's words for each thing you look for, and suggests a follow-up question. Pevok's code decides whether to ask it. Without an AI, candidates get only your questions, and the follow-ups you kept ready. Before an interview, an AI can also [suggest a plan](question-assistant.md).

Run `uv run pevok connect` in a terminal or `./install/connect.sh` with Docker. Choose a provider, enter its key privately and pick a model. You can type a name if the list is unavailable. The optional test sends a made-up answer. Follow the restart message if you changed server settings.

In **Company Settings → AI**, employers can save or remove a key with a fresh authenticator code over HTTPS or on localhost. Pevok checks access to the model list before saving. These keys are encrypted using the server secret. Keep that secret outside database backups. Changing it makes saved keys unreadable. A key in the server settings takes priority. Own server addresses can only be set from the server.

The local speed test times two requests. The first can include loading. Up to three seconds on the second is rated fast, over eight too slow. These are provisional thresholds for a single interview. A busy server may take longer. The 4 GB download is offered with at least 8 GB of memory and 4 GB free when Pevok can measure them. In Docker the host must allow connections from the container on port 11434. Keep that port private.

## Where the settings go

| How you run Pevok | File | After a change |
|---|---|---|
| Docker ([installing](install.md)) | `install/ai.env`, which you make yourself | run `./install/start.sh` again |
| From the code | `.env` | restart the server, and the worker if you run one |

With Docker, AI settings belong in `install/ai.env`. In `install/.env` they never reach Pevok.

## The providers

| Provider in Company Settings | Written as | What to set |
|---|---|---|
| Anthropic | `anthropic:model-name` | `ANTHROPIC_API_KEY` |
| OpenAI | `openai:model-name` | `OPENAI_API_KEY` |
| OpenRouter | `openrouter:model-name` | `OPENROUTER_API_KEY` |
| Google | `google_genai:model-name` | `GOOGLE_API_KEY` |
| Ollama, on your own computer | `ollama:model-name` | no key |
| Your own AI server | `own:model-name` | `PEVOK_OWN_AI_URL`, and `PEVOK_OWN_AI_KEY` if it needs one |

Use the model name exactly as the provider writes it. The model must be able to reply in a form we ask for, called structured output. **Test** tells you if it cannot.

`PEVOK_MODEL`, such as `PEVOK_MODEL=ollama:some-model`, sets the main AI until you choose one in Company Settings. From then on, that choice wins, also when you turn the AI off. The backup and the limit are set in Company Settings only.

## An AI company

Put its key in the settings file:

```sh
OPENAI_API_KEY=your-key
```

The company charges you for what you use. OpenRouter passes requests on to other companies, and candidates are told only "OpenRouter".

Pevok always sends to the company's official address. Settings of the libraries that change it, such as `OPENAI_BASE_URL`, have no effect. If one is set, Pevok says so when it starts. If you use a gateway, connect it as [your own AI server](#your-own-ai-server), so candidates are told about it.

If your server reaches the internet through a proxy, set `HTTPS_PROXY`. `OPENAI_PROXY` and `ANTHROPIC_PROXY` have no effect. LangChain's OpenAI library may then log that the proxy is not detected. That warning is wrong here: the proxy is used.

Pevok also turns off LangSmith tracing, which would send a copy of every request to another company.

## Ollama

Open [Ollama](https://ollama.com). In **Company Settings → AI → Add Model**, choose **Ollama**. Pick an installed model or use **Download** if the list is empty. You can stop the download. No key is needed. Press **Test Model**, review the timings and press **Save**.

Pevok looks for Ollama on the same computer. If it is somewhere else, set its address:

```sh
OLLAMA_HOST=http://192.168.1.20:11434
```

Who candidates agree to depends on where the model runs:

- On the computer that runs Pevok: "ollama". They are told that your company runs the model.
- On another computer: its host name, as for your own AI server.
- In Ollama's cloud: "ollama-cloud". Pevok knows these models by the end of their name, such as `kimi-k3:cloud` or `gpt-oss:120b-cloud`. If you give such a model another name, Pevok cannot tell.

A cloud model works only through an Ollama on the computer that runs Pevok. Through another one, two parties would get the answers, and candidates are told one name. So Pevok refuses it. With Pevok in Docker, `host.docker.internal` counts as another computer too.

For follow-ups, Pevok turns the model's thinking off, keeps replies short, and asks for plain JSON. Left alone, a small model can think for minutes.

### What was tried

On 2026-12-28, with made-up answers from eight kinds of job. Each job has the same facts told fluently, with hesitation and in simple words, and three answers with something missing. "Right" means it asked when something was missing, and moved on when nothing was.

| Model | Right | Time for one answer |
|---|---|---|
| `gpt-4.1-mini` from OpenAI | 48 of 48 | 2.6 seconds in the middle |
| `qwen3.5:4b` with Ollama, on a Mac with an M3 Pro and 18 GB of memory | 46 of 48 | about 2 to 3 seconds |

The small model's two mistakes were extra questions to someone who hesitated and someone who used simple words. That is the unfairness to watch for. Each number is one run, and we improved the wording on some of these answers, so this is a small test and not proof of fairness. The earlier way, where the AI decided by itself, got 10 of 18 right on the three jobs we did not use for tuning. The new one got 18.

Try yours. The three sets are `tuned`, `checked` and `unseen`:

```sh
uv run python scripts/compare_harness.py ollama:qwen3.5:4b --set unseen
```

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
- Pevok never sends your OpenAI key, organization or project to this server.
- Give the final address. Pevok does not follow a redirect.
- With `http://`, answers cross the network unencrypted. Use `https://` for another machine.

If the model thinks before it replies, turn that off on the server. Pevok has no common way to ask for it. The model above, reached through Ollama's OpenAI format, gave no reply in 20 seconds. So connect Ollama as **Ollama**.

Then choose **Your own AI server** and type the model's name as the server knows it.

## When Pevok runs in Docker

Pevok looks for Ollama at `http://host.docker.internal:11434` by default. The install includes the host mapping for Linux. Set `OLLAMA_HOST` in `install/ai.env` to use a different address. For another OpenAI-compatible server on the host, use an address such as `PEVOK_OWN_AI_URL=http://host.docker.internal:1234/v1`.

On Linux the AI server must also listen on an address the container can reach, not only on `127.0.0.1`. For Ollama, that is a setting of the Ollama program itself. Use a firewall so the rest of the network cannot reach it.

## Main AI and backup

You can choose a backup in Company Settings once there is a main AI. It is optional.

- Pevok asks the main AI first. If that fails, it asks the backup.
- Pevok asks two times at most for one follow-up, and waits up to 20 seconds each time. A backup does not make candidates wait longer.
- Without a backup, the main AI is asked a second time. Not if the key or the model is wrong, or the money has run out.
- A model that fails 3 times in a row is left alone for 60 seconds. A failure that one candidate's answer can cause does not count towards this, such as a reply in the wrong form or a refused request. Each server process keeps its own count.
- If nothing works, Pevok asks the follow-up you kept ready for what matters most. Without one, the interview goes on.

The libraries that connect to the providers could also ask again by themselves. Pevok turns that off, so your provider sees the same number of requests as Pevok counts. The same holds for `pevok bench`, so a busy provider can cost it an opinion.

To turn the AI off, press **Change** beside **Main AI**, then **Turn Off**. If you have a backup, choose **Turn Off Both** or **Make Backup Main**. A backup has a **Remove** button in the same place.

## What candidates agree to

Before the interview, candidates are told who may read their answers: the main AI and the backup. You may swap the two later, so nothing is said about which comes first.

| Main AI and backup | What candidates read |
|---|---|
| OpenAI, no backup | "My answers are sent to OpenAI." |
| Your own, no backup | "An AI model run by the company reads my answers." |
| OpenAI and Google | "My answers may be sent to OpenAI and Google." |
| Your own and OpenAI | "An AI model run by the company may read my answers. They may also be sent to OpenAI." |

- Answers go only to companies the candidate agreed to. A backup added later gets nothing from them.
- If none of the agreed companies is chosen any more, that candidate gets only the follow-ups you kept ready.
- Changing the model but not the company needs no new agreement.
- Your own server is known by its host name. A new host name needs a new agreement. A new path or port does not.
- The same is true of Ollama on another computer.
- Ollama on the computer that runs Pevok, and any server at a private address, are described as "an AI model run by the company".

A private address is one of these. Anything else is shown to candidates.

- A name without a dot that starts with a letter, such as `gpu-box`.
- A name ending in `.local`, `.internal`, `.localhost`, `.lan` or `.home.arpa`.
- A number starting with `127.`, `10.`, `192.168.`, or `172.16.` to `172.31.`.
- An IPv6 address that is `::1`, or starts with `fc`, `fd`, or `fe80` to `febf`.

Pevok goes by the address alone. If such an address leads to someone else's service, tell candidates yourself.

The AI receives the question, what you are looking for, what to ask about, and what the candidate said to that question. It is not given their name or email, but they may say them in an answer.

## The monthly limit

Providers charge by tokens, which are pieces of words. Under **Company Settings, AI** you see this month's tokens, and can set the most tokens a month with **Set Limit**. The smallest limit is 1,000. Months follow UTC.

- At the limit, interviews go on with only the follow-ups you kept ready until next month, or until you raise it.
- Requests already on their way still finish, including the backup's. So a month can end a little over the limit.
- **Test** counts too, and is refused at the limit.
- A reply that Pevok cannot use counts too, because the provider charges for it.
- If a provider does not say how much was used, or says 0, Pevok estimates it from the number of letters.

This is not a money limit. Prices differ, so also set one in your provider's own account.

## What Test says

### Before making an invitation link

If an interview uses AI follow-ups, each selected model must pass **Test Connection**
before **Make Link** becomes available. Check the main model first and then the backup.
A successful test from Company Settings counts too. Opening the invitation dialog
only reads the status. Testing sends a fictional answer and may use provider credit.
The candidate's name, email and the actual interview questions stay out of the test.

The server checks again when it makes a link. A test is valid for ten minutes on
the server process that ran it, for the same model and credential. A server restart,
an expired check or a changed credential can require another test. Restart the
server after replacing a key in its environment. A later provider error can clear
the result. The monthly usage limit still applies after a successful check.

If a check fails, fix the connection or change the model in Company Settings.
Interviews with follow-ups turned off need no test. Manual interviews can also run
with no AI configured. An approved **Let AI run it** plan with follow-ups needs a
main model. A successful test cannot guarantee future availability. If a model
goes down during an interview, the existing backup and continuation rules apply.

**Test** asks for a follow-up about a made-up answer. Local Ollama models are asked twice to measure the repeat time. It can cost a little. It changes no setting, so you can test a model before you save it. Pevok never shows the provider's own error text, which can hold a key.

| It says | What to do |
|---|---|
| It works. It wrote a follow-up in … seconds | Nothing. Save it |
| This server has no key for that AI yet | Use **Add Model** to save a key or set it on the server and restart |
| Pevok cannot use Ollama's cloud through an Ollama on another computer | Choose a model that runs on that computer, or see [Ollama](#ollama) |
| This month's AI limit is used up | Raise the limit, or wait for next month |
| The provider refused the key | Check that the key may use this model. Replace it where it was set. It also appears when Pevok could not set the connection up |
| The provider does not know this model | Check the spelling. For your own server, also check the address: a missing `/v1` often looks like this |
| The AI provider reported a billing or credit problem | Check the billing account and quota for the key |
| The provider is busy or has a fault | Wait a minute and try again |
| No answer in time | Check that the AI is running and the address is right, and does not redirect to another. In Docker, see above. A slow model may need more than the 20 seconds allowed |
| This model answered, but not in the form we need | Choose a model or server that supports structured output |
| The AI did not work, and did not say why | Try another model, and read your AI server's own log |

To teach Pevok a new provider, see [adding a provider](add-a-provider.md).
