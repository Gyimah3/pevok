# Pevok

An open source AI interviewer. It asks everyone the same questions, follows up only when something is missing, and leaves the decision to a person.

**Status: early.** Whole text interviews work, with AI follow-ups. There are no scores yet, and nobody has proven it fair with real people, so do not use it alone to decide on real hiring. See [the phases](docs/phases.md).

## How it asks

You list what a good answer shows, one thing on each line:

![A question with three points: what they noticed, what they did about it, how they knew it helped](docs/pictures/what-a-good-answer-shows.png)

1. For each point, the AI must copy the candidate's own words that show it.
2. Pevok checks that they really said it. Words nobody said count for nothing.
3. A point with no proof can get one follow-up question. Pevok's code decides that, not the AI.

Saying "um", or using simple words, should change nothing. Only the facts count. The rules are in [this decision](docs/decisions/0007-lead-review.md), and you can [run our test](docs/ai.md#what-was-tried) on your own AI.

## What works today

**For employers**

- Write the interview yourself, or give the job description and let the AI suggest a plan. You review and approve it before anyone is invited.
- Connect OpenAI, Claude, Gemini, OpenRouter, your own server, or a free model on your own computer with Ollama. Set a backup and a monthly limit.
- Invite people with a private link, read their answers, decide, and tell them.
- Watch an interview live, and give the AI a hint. The candidate is told before, and sees a sign while you watch.
- Show your own name and logo.

**For candidates**

- See what each question is about, and which AI company reads the answers, before starting.
- Ask for a person instead. Take a copy of the data, or delete it.

**For students:** practise with ready questions, if the server allows it.

**Not built yet:** scores and reports, voice, camera and screen sharing, code tests, emails.

## Install

With Docker running:

```sh
./install/start.sh you@example.com
```

It prints the link that creates your account. See [installing and sharing](docs/install.md).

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
