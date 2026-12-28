import { Do } from "../inside/parts";
import { Icon } from "../parts";
import { api, type Practice, type Try } from "./client";

export const SaveIt = ({
  practice,
  number,
  answer,
  onChange,
}: {
  practice: Practice;
  number: number;
  answer: Try;
  onChange: (practice: Practice) => void;
}) => (
  <Do
    disabled={answer.saved}
    doing="Saving"
    done="Saved. Find it under Saved"
    work={async () => {
      await api.post("/saved", { practice_id: practice.id, message_id: answer.message_id });
      onChange({
        ...practice,
        questions: practice.questions.map((q, i) =>
          i === number
            ? {
                ...q,
                answers: q.answers.map((a) =>
                  a.message_id === answer.message_id ? { ...a, saved: true } : a,
                ),
              }
            : q,
        ),
      });
    }}
  >
    <Icon name={answer.saved ? "check" : "mark"} />
    {answer.saved ? "Saved" : "Save Answer"}
  </Do>
);
