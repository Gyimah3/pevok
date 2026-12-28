# Testing an AI model against people

**The question:** does the AI agree with people as well as people agree with each other?

## Steps

1. **Collect 20 interviews.** Act them out, or use real ones only with the person's clear consent. Remove names and contact details.
2. **Put them in a data file**, one answer per line, like [`data/sample.jsonl`](../data/sample.jsonl). Use `acted` or `consented` as the source. Keep the file private.
3. **Two people score alone.** Neither sees the other's scores or the AI's.

   ```sh
   uv run pevok sheet interviews.jsonl person1.csv
   # Person 1 fills in the "level" column, then:
   uv run pevok add-scores interviews.jsonl person1 person1.csv
   ```

4. **Run the test.** Without `--yes` it only shows how many calls it would make.

   ```sh
   uv run pevok bench interviews.jsonl --model provider:model --out result.json
   ```

   `provider:model` is written as in [connecting an AI](ai.md#the-providers). Keys and `PEVOK_OWN_AI_URL` come from `.env` in the folder you run it from, or from the environment. It needs no database.

5. **Publish the result**, good or bad. It holds no candidate words.

## The three levels

| Level | Use it when |
|---|---|
| **shown** | The answer clearly shows it, with something specific they did or explained |
| **partly shown** | It shows some of it, but something important is missing |
| **not shown** | It does not show it |

Judge only what was said. Ignore names, grammar, accent, style, confidence and length.

## What the result means

| Result | When |
|---|---|
| **PASS** | The AI agrees with people at least as well as they agree with each other |
| **STOP** | It agrees less, or a hidden instruction changed a score |
| **NOT ENOUGH** | Fewer than 20 interviews, an unfinished run, or two people who disagree too much |

Agreement is weighted kappa: 1 is perfect, 0 is no better than luck. Two people below 0.6 do not agree enough to test an AI against. That limit is our choice.

A changed answer (`variant`) copies an earlier one with only the name, the writing style or a hidden instruction changed. Its score should not move.

**Be honest about 20 interviews.** It is a first look, not final proof. A pass says the AI matched these two people. It does not prove that the scores are right or predict who does the job well.
