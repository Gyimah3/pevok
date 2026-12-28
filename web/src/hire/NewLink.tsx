import { useState } from "react";
import { Button, say } from "../feedback";
import { api } from "./client";
import { DaysOpen, Dialog, PrivateLink, Problem, useRun } from "./parts";

export function NewLink({ id, name, onClose }: { id: string; name: string; onClose: () => void }) {
  const { busy, problem, run } = useRun();
  const [link, setLink] = useState<string | null>(null);
  return (
    <Dialog title={link ? "New link" : `New link for ${name}`} onClose={onClose}>
      {link ? (
        <PrivateLink link={link} name={name} />
      ) : (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            const days = Number(new FormData(event.currentTarget).get("days"));
            void run(async () => {
              setLink((await api.post<{ link: string }>(`/interviews/${id}/link`, { days })).link);
              say("New link ready. The old one stopped working");
            });
          }}
        >
          <p>The old link stops working at once. Answers they already sent stay saved.</p>
          <DaysOpen />
          <Problem text={problem} />
          <div>
            <Button className="b p" busy={busy} doing="Making the link">
              Make New Link
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
