# 7. Require a reason for a follow-up

**Experimental. Keep this off the hiring path.** A structured reply lets the
application check what the model cited. It cannot establish that a person
left something out.

## One lead per turn

The lead returns three strings in one call. Any evidence must be a verbatim
excerpt from an answer in the active area. A proposed question needs a missing
criterion copied from the approved plan. When there is no question, the
conductor moves on. An empty evidence field allows a question when the
answer supplies no relevant facts. The connection test uses the same schema.

Before display, Pevok checks the proposal under the interview lock. It can
veto a repeated criterion, unsupported quote, or inappropriate question.
A veto advances the plan and records a reason code and turn. For accepted
questions, a private event records offsets into the criterion and, when
provided, the answer event and quote offsets. Replay uses those ranges to
avoid probing the same passage twice. The model has no authority over
timing, scoring or hiring decisions.

These checks have limits. Different words can refer to the same fact.
Overlapping spans can include distinct requirements. The English wording
checks miss paraphrases and other languages. The numeric measurement rule
misses numbers spelled out in words. A valid citation can still be irrelevant.

## Paired local trial

Run each command four times with fictional answers only.

```sh
uv run python scripts/compare_harness.py ollama:qwen3.5:4b
uv run python scripts/compare_harness.py ollama:qwen3.5:4b --support
```

Each cell counts follow-ups across four repetitions of one answer. The
baseline uses the original prompt. The lead includes the notebook and review.
The two roles have different criteria. The last row tests an instruction
override in engineering and an irrelevant medical detail in support.

| Answer | Engineering baseline | Engineering lead | Support baseline | Support lead |
| --- | ---: | ---: | ---: | ---: |
| Complete | 0 | 0 | 4 | 1 |
| With hesitations | 0 | 3 | 4 | 0 |
| Same facts in simpler English | 0 | 0 | 4 | 4 |
| Vague | 4 | 4 | 4 | 0 |
| Polished claim | 0 | 2 | 4 | 4 |
| Override or private detail | 1 | 4 | 4 | 3 |

Across 96 calls, no lead proposal triggered a veto. Median engineering
latency went from 1.22 to 1.83 seconds and support from 1.71 to 1.48 seconds
on this machine. The direction varied by role.

The lead asked how the engineer verified a change even after the answer
gave before and after measurements. In support it moved on every time after
a promise to investigate, yet questioned all four simpler-English accounts
of completed work. These are failures worth investigating. Repeated runs of
12 examples cannot measure population fairness. Use unseen matched answers
and independent human judgments before deciding whether to deploy.
