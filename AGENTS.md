# Working on Pevok

For people and coding agents.

- Read `docs/architecture.md` first. Its rules must stay true.
- Write a failing test, then the code. Run `make check` before saying something is done.
- Read related rows with `load`, never inside a loop. Lists come in pages. See `docs/queries.md`.
- Ask before adding a dependency, starting the next phase, or using a paid AI model.
- Never commit secrets or real candidate data. Never put candidate words in logs.
- Do not copy code from a project unless its licence allows it.
- A flaky test is a bug. Do not hide it with retries.

## One work tree for each job

`main` stays clean. Each job gets its own branch and folder beside it:

```sh
git worktree add -b invites ../pevok-invites
cd ../pevok-invites && make setup
```

After merging: `git worktree remove ../pevok-invites`.

Work trees share the databases, so run `make check` in one at a time.
