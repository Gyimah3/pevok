# Pevok

An open source AI interviewer that shows its proof: every score comes with the candidate's exact words, and a person makes the decision.

**Status: early foundation.** An interview runs from start to finish, but there are no pages or accounts yet. See [the phases](docs/phases.md).

## Start

You need [uv](https://docs.astral.sh/uv/), Docker and Make.

```sh
make setup    # install everything and make a private .env
make serve    # start the database and the server on http://127.0.0.1:8700
uv run pevok new-interview data/sample-interview.json   # make one interview and its key
make check    # everything that must pass before a commit
```

## Find your way

- [How it fits together](docs/architecture.md)
- [Testing an AI model against people](docs/benchmark.md)
- [The live connection](docs/live-connection.md)
- [Asking the database](docs/queries.md)
- [Why we chose this](docs/decisions/)
- [How to contribute](CONTRIBUTING.md)

Apache-2.0 licence.
