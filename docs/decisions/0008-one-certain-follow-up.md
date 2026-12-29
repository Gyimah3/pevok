# 8. One certain follow-up where it matters most

**Agreed with the project owner on 2026-12-29.** Tested only on made-up answers.

## What went wrong before

A follow-up came only when a point had no proof. In one made-up interview the AI took "It felt much
better after that" as how they checked it, so all six answers looked complete and nobody was asked
anything more.

## Now

- The report starts with at most five things. A question that holds one of them always gets a
  follow-up, if the clock allows it and the employer allows follow-ups.
- Something is missing: we ask about that, what matters most first.
- Nothing is missing: we go one step deeper into what they said. Once for each question.
- They do not know: one easier, related question. It says that not knowing is fine and can be
  skipped. Their answer is shown to the employer, and is never proof of the first point.
- All other questions get a follow-up only when something is missing.
- For each of the five, the employer can keep a question ready. The AI drafts them after a plan is
  approved. We ask it when no AI replies, or when the AI's own question fails a check, needs only a
  yes or no, or repeats the point. We never ask it after "I don't know".
- A point we had no time to ask about shows as "Not asked".

The AI still decides nothing. It says where the words leave most to explain, and whether the person
said they do not know. Our code ignores the second if there is proof of any point.

## Limits

- A small model takes "I don't understand the question" for "I don't know". The person then gets
  the easier question, and their answer to it does not count as proof.
- It can take thin words as proof. The certain follow-up makes up for that, and the report shows the
  whole sentence, so a person can judge.
- Its question can be weak: it once asked how fast something was done when the person had said so.
  The easier question is sometimes in English when the question was in another language.
- The checks for a yes or no question are for English.
- The result keeps "Clear evidence" even if the next answer weakens it. The two answers stand
  together, because only a person may take evidence away.

## What we measured

One run with local Qwen 3.5 4B on 2026-12-29, on made-up answers. These are small sets.

- Questions that hold what matters most: a follow-up was asked in 36 of 36. "I don't know" was told
  apart in 35 of 36. It dug where the answer was thinnest in 11 of 12.
- Other questions: it asked, or rightly did not ask, in 74 of 78. Two of the misses were thin
  answers taken as complete, two were questions nobody needed.
- About 2 to 3 seconds for each answer.

## Try it

```sh
uv run python scripts/compare_deeper.py ollama:qwen3.5:4b --set unseen
```
