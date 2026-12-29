<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/logo-dark.svg">
  <img src="docs/pictures/logo-light.svg" alt="" width="72">
</picture>

# Pevok

### The open source AI interviewer that shows its proof

It asks your questions, follows up on what is missing, and backs each point it finds with the candidate's own words.<br>
Runs on your own server, with the AI you choose. A person always decides.

[**Install**](#install) · [Features](#features) · [Coming next](#coming-next) · [Docs](#find-your-way) · [Contribute](CONTRIBUTING.md)

<img src="docs/pictures/pevok.gif" alt="A candidate types an answer about a slow search page while an employer watches. The AI finds two points in the answer, then asks: Did you verify the speed improvement?" width="100%">

<sub>A real interview with made-up people, asked by a free AI model on a laptop. Waiting is cut short.</sub>

</div>

## Features

<table>
<tr>
<td width="50%" valign="top"><b>Proof, not a feeling</b><br>The AI must point at the candidate's exact words. Pevok checks they were really said.</td>
<td width="50%" valign="top"><b>Follow-ups with a reason</b><br>It asks more only when a point is missing, and only while there is time.</td>
</tr>
<tr>
<td width="50%" valign="top"><b>Watch live, and send hints</b><br>See answers as they are typed, and tell the AI what to ask about next.</td>
<td width="50%" valign="top"><b>Questions from a job description</b><br>Paste the job, and the AI drafts a plan. You edit and approve it.</td>
</tr>
<tr>
<td width="50%" valign="top"><b>Any AI, or a free one</b><br>OpenAI, Claude, Gemini, OpenRouter, your own server, or Ollama with no key.</td>
<td width="50%" valign="top"><b>Yours to run</b><br>Your server, your database, your name and logo. Set a backup AI and a monthly limit.</td>
</tr>
<tr>
<td width="50%" valign="top"><b>Fair to candidates</b><br>They see what each question is about first. They can ask for a person, and download their answers.</td>
<td width="50%" valign="top"><b>Practice for students</b><br>A separate side with ready questions, hints and a clock. No AI, no marks.</td>
</tr>
</table>

## Say what a good answer shows

<img src="docs/pictures/what-a-good-answer-shows.png" alt="A question, Tell me about a time you made something faster, with three points: what was slow, how they found the cause, how they checked it was faster" width="520">

1. You write the question and what a good answer shows.
2. For each point, the AI copies the words that show it. Words nobody said count for nothing.
3. A point with no proof can get a follow-up. Pevok's code decides that, not the AI.
4. What matters most to you always gets a follow-up when there is time, even after a good answer: "What made you sure of that?"
5. "I don't know" is fine. Pevok tries one easier question, then moves on.

Saying "um", or using simple words, should change nothing. Only the facts count. Read [the rules](docs/decisions/0007-lead-review.md), or [run our test](docs/ai.md#what-was-tried) on your own AI.

## See the proof, then decide

Before you invite anyone, choose up to five things that matter most. Pevok suggests them. Every result starts with those five, and the candidate's own words for each:

- **Clear evidence**, **Not enough evidence** or **Not asked**. What Pevok never asked is not held against anyone.
- Press one to read the full answer, with the evidence marked.
- No score, and no "hire" or "reject". An AI marked the evidence, and it can be wrong. You decide.

## Watch every interview as it happens

<img src="docs/pictures/live.png" alt="The Live page with four interviews going on, each showing the question, the progress and the time left" width="800">

Open one to follow the answer and see which points are shown so far. Candidates are told before they agree, and see a sign while you watch.

## Give the AI a hint

<img src="docs/pictures/hint.png" alt="An employer watching an answer sends the hint: Who else was affected by the slow page" width="800">

Think of something worth asking? Send it while they answer. Only the AI sees your hint, and it uses it after the answer if it still helps. Pevok refuses hints about the person instead of the work, such as "Are they married?".

## Install

**New to this?** Follow [the step by step guide](docs/start-here.md) for Mac, Windows and Linux. You do not need to know how to code, and you do not need Python.

If you already have [Docker](https://docs.docker.com/get-started/get-docker/) and Git:

```sh
git clone https://github.com/Gyimah3/pevok.git
cd pevok
./install/start.sh you@example.com
```

It prints the link that creates your account. Then open **Company Settings → AI → Add Model** to connect an AI. To invite people outside your computer, see [installing and sharing](docs/install.md).

## Coming next

None of this is built yet. We build it in this order.

- [ ] **Speak your answer.** Pevok reads the question aloud. Talk, fix the text, then send.
- [ ] **Voice to voice.** A live call where both sides talk, pause and interrupt, like a real interview. Free voices on your own computer first, then ElevenLabs and others with your own key.
- [ ] **Camera and screen sharing.** The employer chooses, and the candidate is told before agreeing.
- [ ] **Code tests that really run.** Write code, run it, and explain it.
- [ ] **Invite Pevok to Google Meet.** Add it to a meeting, and it holds the interview there. Other meeting tools after that.
- [ ] **For bigger teams.** Company sign-in, team roles, emails and links to hiring systems.
- [ ] **Connect your own AI agent**, and use Pevok's interviewer from your own app.

Want one of these sooner? [Tell us](https://github.com/Gyimah3/pevok/issues) or [help build it](CONTRIBUTING.md).

## Where it stands

Pevok is early. Everything under [Features](#features) works today, in writing, from start to finish.

Nobody has proven it fair with real people yet, so do not use it alone to decide on real hiring. We will publish the numbers when we have them. See [the phases](docs/phases.md).

## Work on the code

You need [uv](https://docs.astral.sh/uv/), Node 22 or newer, Docker and Make.

```sh
make setup    # install everything and make a private .env
make serve    # start the database and the server on http://127.0.0.1:8700
uv run pevok add-employer you@example.com   # make the link that creates your account
make check    # everything that must pass before a commit
make e2e      # take real interviews in a real browser
```

## Find your way

- [Start here: set up step by step](docs/start-here.md)
- [How it fits together](docs/architecture.md)
- [Connecting an AI](docs/ai.md) with `uv run pevok connect` or `./install/connect.sh`
- [Planning an interview with an AI](docs/question-assistant.md)
- [Adding a provider](docs/add-a-provider.md)
- [Testing an AI model against people](docs/benchmark.md)
- [The live connection](docs/live-connection.md)
- [The employer's side](docs/employers.md)
- [The practice side](docs/practice.md)
- [Accounts](docs/accounts.md)
- [Installing and sharing](docs/install.md)
- [Asking the database](docs/queries.md)
- [Why we chose this](docs/decisions/)
- [How to contribute](CONTRIBUTING.md)

## Licence

Copyright 2026 Gyimah Gideon ([gideongyimah19@gmail.com](mailto:gideongyimah19@gmail.com)). Free to use, change and share under the [Apache-2.0 licence](LICENSE). Keep the [NOTICE](NOTICE) when you share it.
