# Interview planning

The employer supplies the work, priorities, level, tone, time and follow-up limit.
The assistant drafts three openings. Rewrite opens a comparison dialog for a single question. Rewrite All replaces the set.
Add Question asks for one more, up to six, on a topic the employer gives or one the AI picks.
The employer can edit and remove areas. Both AI modes require review. “Let AI run it”
also requires a positive follow-up allowance. Both use the existing text interviewer
once approved. There is no autonomous hiring decision.

## Who controls each step

1. The editor saves the brief with the template version. Planning reads that version
   and releases its database connection before calling the provider.
2. PlanningTask checks for missing information, a valid rewrite index and enough time.
   ChosenAI checks the named Main model and the monthly limit before each request.
   The planner never silently forwards a job to a backup. The existing live
   follow-up service has its own candidate consent and backup rules.
3. The prompt contains the job details, priorities, constraints and previous openings.
   For guided edits it also includes the original area and up to 500 characters of
   editing guidance. The older unguided API uses the skill and skips the old wording.
   Company name, candidate records, keys and other templates stay out of the prompt.
   Employers should remove personal information from free text.
4. The provider adapter requests structured output. Ollama receives JSON mode.
   Other adapters can use a schema or a tool response. A tool response only carries
   data. No model has access to actions. The request has a 90 second deadline and
   asks for at most 1,400 output tokens for a plan or 400 for a guided edit. Failed calls count toward usage when possible.
5. For a guided edit, every adapter returns a single question. Pevok retains the
   original skill, rationale and points. Only Use This Question edits the
   draft. Closing the dialog discards any result, including a late response.
   Adjust Request keeps the instructions for another attempt. Guidance stays out
   of the saved draft. For a whole plan, Pevok parses the same Proposal for every adapter. Each area contains a skill,
   rationale, opening and a list of two to four points a good answer shows. The reply form
   requires a list, so a sentence is refused. Follow-ups come from these points. Pevok checks the count,
   rejects extra keys, repeated openings, blank fields and some sensitive prompts.
   A failure leaves saved questions alone. A person checks relevance, assumptions,
   accessibility and fairness against the brief. English phrase checks miss
   paraphrases and other languages and can flag harmless prompts.
   For Add Question, the prompt also has the skills already covered and the optional
   topic. The reply is a single new area with the same checks. The dialog shows it with
   its effect on the time. If each opening would get less than five minutes, it suggests
   a longer interview, and the employer can keep the old length. Five minutes is our first
   guess, to be checked with real people. Nothing is saved until they add it. Points
   copied from the example in our own prompt are refused, because small models do that.
6. Approval locks and checks the version again, reviews edits and creates timed
   questions. Pevok reserves one minute per allowed follow-up when allocating
   opening times. The live clock still controls the total. Candidates see the
   evidence criteria before starting. The brief and rationale stay out of the
   invitation. Approval sends nothing.
7. After approval the page asks the Main model once more, for one deeper question on each of the
   five things the report shows first (`ai/deeper.py`, at most 600 output tokens). Unfair ones,
   private ones and echoes of the point are left out. If it fails, the approval still counts.
   The employer reads and changes them under Follow-Ups, and can have empty ones written there.

## Running the harness

Run `make check` in one worktree at a time. The provider tests use installed
adapters against local HTTP stand-ins. They exercise a valid plan, a private
point, a sentence where a list belongs, an extra decision field and an incorrect number of areas for each adapter.
Integration tests cover permissions, versions, approval, usage and rejected
rewrites. The browser test in `web/e2e/planning.spec.ts` checks the review flow
and preservation of a draft after a failed rewrite.

Adapter tests establish protocol compatibility. A particular model may still
lack structured output support or produce poor questions. Before extending this
to an autonomous interviewer, compare fictional clear, nervous, second-language
and polished but unsupported answers to the same job. Check which evidence
was already given, which follow-up was justified and whether comparable answers
got equal chances. Keep those quality findings separate from protocol pass rates.
