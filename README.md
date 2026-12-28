# Pevok

An open source AI interviewer that shows its proof: every score comes with the candidate's exact words, and a person makes the decision.

**Status: early foundation.** A candidate can take a whole text interview in the browser. Employers can write questions, invite people, read the answers and decide. Students can practise, if the server allows it. Scoring is not proven yet, so do not use it for real hiring. See [the phases](docs/phases.md).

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

Apache-2.0 licence.
