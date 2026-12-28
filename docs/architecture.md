# How it fits together

```text
browser ──/live──> realtime ──> interviews ──> events ──> database
                      ^                                      │
                      └────────── reads new events ──────────┘
                                                             │
AI model <── providers    scoring <── benchmark    jobs <────┘
```

**The database is the only source of truth.** The live connection repeats what is saved there and keeps nothing important itself.

## The parts

Each part is a folder in `src/pevok`. It may only use the parts listed. `tests/unit/test_boundaries.py` fails if this is broken.

| Part | What it does | May use |
|---|---|---|
| `core` | settings and secret keys | nothing |
| `providers` | opens any AI model, from one place | nothing |
| `scoring` | gives an answer a level, with a checked quote | core |
| `benchmark` | compares an AI model with two people | scoring |
| `db` | tables and the database connection | core |
| `events` | the ordered record of an interview | db |
| `jobs` | slow work that survives a crash | db |
| `interviews` | who may enter, what happens next, and saving it | core, db, events, jobs |
| `realtime` | the live connection | core, db, events, interviews |
| `api` | puts the web server and worker together | core, db, interviews, jobs, providers, realtime |
| `cli` | the `pevok` command | core, db, api, interviews, jobs, benchmark, scoring, providers |

## How one answer moves

1. `realtime` receives it and `interviews/run.py` saves it. The clock stops.
2. `interviews/conductor.py` checks whether there is time for a follow-up.
3. If there is, a saved job asks the AI for its words. If the AI fails twice, the interview goes on without one.
4. The conductor picks the next question, or ends the interview.

## Rules that must stay true

1. An answer is saved before the screen says "saved".
2. Sending the same message twice saves it once.
3. Candidates never receive events meant for the employer.
4. A candidate's words are data, never instructions, and never appear in logs or error text.
5. A score needs the candidate's exact words. No proof means no score.
6. Our code controls the clock and the order of questions. The AI does not.
7. Nothing is remembered from one candidate to another.

## Not built yet

`scoring` is not connected to an interview. Sign-in, consent, employer accounts, connection limits and the web pages do not exist yet. The clock keeps running while a candidate is disconnected.
