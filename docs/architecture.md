# How it fits together

```text
browser ──/live──> realtime ──> interviews ──> events ──> database
                      ^                                      │
                      └────────── reads new events ──────────┘
                                                             │
AI model <── providers <── ai <── jobs <──────────────────────┘

scoring <── benchmark
```

**The database is the only source of truth.** The live connection repeats what is saved there and keeps nothing important itself.

## The parts

Each part is a folder in `src/pevok`. It may only use the parts listed. `tests/unit/test_boundaries.py` fails if this is broken.

| Part | What it does | May use |
|---|---|---|
| `core` | settings and secret keys | nothing |
| `providers` | opens any AI model from one place, gives speech its shape, and handles failing providers | nothing |
| `scoring` | gives an answer a level, with a checked quote | core |
| `benchmark` | compares an AI model with two people | scoring |
| `db` | tables and the database connection | core |
| `events` | the ordered record of an interview, and the change log | db |
| `jobs` | slow work that survives a crash | db |
| `interviews` | questions, invitations, who may enter, what happens next, and the decision | core, db, events, jobs |
| `practice` | practice interviews, their questions and saved answers | core, db |
| `ai` | which AI is asked, what candidates agreed to, and how much was used | core, db, interviews, providers |
| `accounts` | how candidates, employers and people who practise sign in | core, db |
| `realtime` | the live connection | accounts, core, db, events, interviews |
| `api` | puts the web server and worker together | accounts, ai, core, db, events, interviews, jobs, practice, providers, realtime |
| `cli` | the `pevok` command | accounts, ai, core, db, api, interviews, jobs, benchmark, scoring, providers |

## How one answer moves

1. `realtime` receives it and `interviews/run.py` saves it. The clock stops.
2. `interviews/conductor.py` checks whether there is time for a follow-up.
3. If there is, a saved job asks the AI for its words: the main one, then the backup. Pevok asks twice at most, and the libraries never ask again by themselves. If both tries fail, the question the employer kept ready is asked, or none. `interviews/harness.py` decides what a follow-up is about. See [connecting an AI](ai.md).
4. The conductor picks the next question, or ends the interview.
5. An answer that can lead to no follow-up is read after the interview has moved on, so nobody waits for it. `interviews/findings.py` works out from the saved record what the report says about each thing the employer asked for. `interviews/important.py` picks the five it shows first: the employer's choice, or the first thing of each question.

## The pages

`web` holds the pages, in TypeScript and React. Candidates use `/interview` and never download the employer's pages, which are in `src/hire` and open at `/hire`. The practice pages are in `src/practice` and open at `/practice`. What both share is in `src/inside`. `make web` builds them and the same server serves them, so one address is enough. The private link carries the key after `#`, which browsers never send to a server. The page then removes it from the address bar.

- `state.ts` works out what to show from the server's messages alone.
- `connection.ts` keeps the line open and sends an answer again until it is saved.

## When the connection drops

The live connection leaves a sign of life every 4 seconds. A candidate counts as offline after 10 seconds without one.

- Time lost offline is given back, up to 2 minutes for the whole interview.
- If the question's time still runs out, it closes. The next one waits unseen until they return.

## Rules that must stay true

1. An answer is saved before the screen says "saved".
2. Sending the same message twice saves it once.
3. Candidates never receive events meant for the employer.
4. A candidate's words are data, never instructions, and never appear in logs or error text.
5. A score needs the candidate's exact words. No proof means no score.
6. Our code controls the clock and the order of questions. The AI does not.
7. No interview starts before the candidate agrees to it. If an AI takes part, that is what they agree to.
8. The private link alone never opens an interview. The candidate must be signed in.
9. Nothing is remembered from one candidate to another.
10. A candidate account never opens the employer's pages, even with the same email.
11. An invited candidate keeps the questions they were given. Later edits reach new invitations only.
12. Deleting a candidate removes every answer. The change log stays, so it never holds a candidate's name, email or words.
13. A candidate's copy exists only after they finish, because it shows every question.
14. Answers go only to the AI companies the candidate agreed to, the backup included. A company the employer picks later gets nothing from that candidate, and neither does an address that a redirect or a setting of a library points to. If none of the agreed ones is chosen any more, there are no follow-up questions.
15. Practice is kept in its own tables. No employer page or request can reach it.
16. Nobody watches a candidate who was not told before agreeing, or without a sign on the candidate's screen. Words that are not sent yet leave their device only while that sign shows, and are never saved, logged or given to an AI.
17. A watcher's hint goes through the same fairness checks as the AI's own questions. The candidate never sees it, and the change log says who sent one.

## Not built yet

Watching shows words only: there is no camera, screen sharing or recording. `scoring` is not connected to an interview, so employers see answers without scores. Pevok sends no email: employers send each link themselves. Everyone with an employer account sees everything; roles do not exist yet. Neither do connection limits, or a way to delete an employer account. Practice has no AI, so it gives no marks. No real speech provider is included, and Pevok does not speak or listen yet. A coding agent cannot be used as the AI.
