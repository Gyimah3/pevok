# 7. Our code decides whether to ask

**In use since 2026-12-28, with the project owner's yes.** Tested only on made-up answers. People
still have to check it with real ones before anyone calls it fair.

## What went wrong before

We asked an AI "is something missing?" and it guessed. It let vague answers through, and asked
people who hesitated for proof they had already given.

## Now

- What the employer looks for is a list of points, one on each line.
- For each point the lead copies the candidate's words that show it, and writes one question. Its
  reply has no field for a decision, a score or a verdict.
- `evidence.py` looks for those words in the answer. Words nobody said count for nothing. It allows
  for a dropped "um" or a tidied verb, because an exact match punished people who hesitate. It
  refuses a quote that drops a "not".
- Our code asks about the first point with no proof. Each point gets one question, for everyone.
  Since [decision 8](0008-one-certain-follow-up.md) what matters most always gets a follow-up.
- The question still passes the checks for private, leading, double and repeated questions. If it
  fails one, we try the next point with no proof.
- A private `lead_review` event keeps which point had proof, and where the words are. It is a place
  to look, never a score.
- Every answer is read, also the last one to a question and the answer to a follow-up. The candidate
  never waits for a reading that cannot lead to a question. If the AI fails, we try again later.

## Limits

- A quote shows that someone said it, not that it is true.
- If the employer writes everything in one sentence, that is one point, and half an answer passes.
  So the interview page asks for a list.
- The wording checks are for English. Other languages have only the instructions to the AI.

## Try it

`data/follow-up-cases.json` holds made-up roles. Each tells the same facts fluently, with
hesitation and in simple words, and has three answers with known gaps. The wording was tuned on
`tuned`. `checked` was looked at while fixing the search for words. Judge a change on roles nobody
has looked at yet, so add new ones. `named` has short answers, tool names and "I don't know".
Nobody has looked at the results of `named-unseen` yet. Run it once, when the wording is final.

```sh
uv run python scripts/compare_harness.py ollama:qwen3.5:4b --set unseen
uv run python scripts/compare_harness.py ollama:qwen3.5:4b --set unseen --path baseline
```
