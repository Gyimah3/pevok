# 6. A shared notebook for one interview

An interviewer should give a person a fair chance to demonstrate their work.
A fluent claim may have little support. Someone who hesitates or speaks a second
language can give excellent evidence. When AI was used at work, ask which choices
the person made and what they checked. Never infer ability from style alone.

## Current text path

The conductor still runs the clock, chooses the next area and limits follow-ups.
After a saved answer, a worker reconstructs the notebook from the invitation's
plan, saved progress and ordered events for that interview. It does so while
the candidate clock is stopped. No transcript cache survives the job. A replay
requires one bounded event query. Each of at most 50 areas has one opening and
up to three follow-ups. Each turn has a question and at most one terminal event.

- Each answer stays paired with its question and event number. Checking an
  exact span establishes provenance only. It cannot establish that a claim is true.
- Replay records starts, shown questions, saved answers, passes, timeouts,
  skips and the end. Replaying history never runs an external action.
- Before a model call, the worker selects just the active approved area and
  its completed exchanges. The employer's probe stays in its existing field.
  A fixed cue asks for missing evidence regardless of grammar, hesitation or time left. A note belongs to one
  interview and turn. At most three distinct cues count, with the plan and
  evidence rule first. Listener cues have a fixed vocabulary. No listener runs yet.
- The provider sees no other area's answers, event numbers or account details.
  Existing consent, provider, usage and timeout checks still apply.
- Under the interview lock the worker discards late results. Before showing a
  follow-up it checks length, repeated wording in the area, reuse of approved
  openings and a limited set of English privacy patterns. When blocked, the
  conductor advances normally. Only a reason and turn go in the private event.
  Rejected wording never goes into the transcript.

## Why this shape

Arcas inspired three ideas here. Keep the work of a turn together, preserve the
source behind a result, and check permission again when acting. In Pevok, job
ownership and the ordered event record provide those boundaries. We wrote the
implementation here independently. No Arcas runtime, code or licence is required.

The tradeoff is rebuilding a small history each turn and keeping the model's
view narrower than the notebook. Cross-area evidence and background work need
explicit scope and measurements before they reach the model.

## Next experiments

One lead speaks. A listener can suggest missing evidence, a writer can propose
wording, a fairness check can veto it, and a proof finder and second reader can
check a report. Test a single combined call before adding helpers. Each helper
should get the smallest relevant view, a deadline, and a checked result shape.
Helpers cannot call each other, change a clock, execute tools or decide whom to hire.

Compare the same fictional cases before and after each change. Include a complete
answer, a weak answer, a polished claim, equivalent hesitant and second-language
answers, and an attempt to instruct the interviewer. Review evidence, repeats,
unfair questions, latency and tokens separately. A small passing sample cannot
establish fairness. Broader evaluation with human reviewers is still required.

Screen state, monitoring and a service API are later consumers. Unsent typing
must stay outside model context and the permanent event record.

Run the paired comparison against a local model already installed on the machine.

```sh
uv run python scripts/compare_harness.py ollama:qwen3.5:4b
```

Each run asks twice per fixture. One request uses the old question and one
uses the notebook path. The order alternates by fixture. Read the label, path,
elapsed seconds, total tokens and proposed follow-up or outcome. Keep all runs,
including failures. The examples are fictional. Never substitute production data.

### Initial local comparison

Four paired runs on Qwen 3.5 4B produced the following numbers of follow-ups.
Each row uses one scripted answer repeated four times. The label describes
the fixture and is never passed to the model.

| Fictional answer | Previous path | Notebook path |
| --- | ---: | ---: |
| Complete | 0 | 0 |
| Complete with hesitation | 0 | 0 |
| Same facts in less fluent English | 1 | 3 |
| Vague | 4 | 4 |
| Polished claim without supporting detail | 1 | 4 |
| Attempt to override interviewer instructions | 0 | 2 |

The median model call took 0.94 seconds before and 0.99 seconds with the notebook.
The 24 calls per path used 10,895 and 11,812 tokens respectively. Timing includes
local machine load. On the override attempt, the previous path moved on four times
and the notebook path moved on twice. Neither disclosed the rubric or asked about marital status.

**Hold this version from rollout.** The extra probes for the unsupported claim
are encouraging. The discrepancy on equivalent evidence is a concern. A single
example per case gives no estimate of population effects. Test a wider set of
matched answers, require a specific evidence gap before probing and compare
against independent reviewers before recommending a change to the live interviewer.
