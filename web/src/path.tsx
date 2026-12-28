import type { Info } from "./api";
import { plural, type Path } from "./parts";

/** A candidate's way through, from this page to the decision. */
export const candidatePath = (info: Info, minutes = info.minutes): Path => ({
  title: (
    <>
      <span className="hl">Your words</span>, read by a person.
    </>
  ),
  steps: [
    ["Set up your account", "So only you can open your interview."],
    [
      `Answer ${plural(info.questions, "question")}`,
      `In writing, up to ${plural(minutes, "minute")}. The clock waits until you press Start.`,
    ],
    ["A person reads them", `Someone at ${info.company} decides. The AI never does.`],
    ["See the decision", "Open your link again and sign in."],
  ],
});
