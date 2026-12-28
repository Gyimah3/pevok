import { useState } from "react";
import { download } from "../api";
import { say } from "../feedback";
import { Dialog, Do } from "../inside/parts";
import { Prove, SignInSettings } from "../inside/security";
import { Group, Line, Profile, SettingsPage, type Parts } from "../inside/settings";
import { api, useLoad, type Me } from "./client";

const PARTS = {
  profile: ["You", "Profile", "user"],
  security: ["You", "Sign-in and security", "lock"],
  data: ["You", "Your data", "clock"],
} as const satisfies Parts;
type Part = keyof typeof PARTS;

export function Settings({
  part,
  me,
  onMe,
  onGone,
}: {
  part?: string;
  me: Me;
  onMe: (me: Me) => void;
  onGone: (me: Me) => void;
}) {
  const now: Part = part && part in PARTS ? (part as Part) : "profile";
  return (
    <SettingsPage base="/practice/settings" parts={PARTS} now={now}>
      {now === "profile" && <Profile api={api} me={me} onMe={onMe} />}
      {now === "security" && <SignInSettings api={api} />}
      {now === "data" && <Data onGone={onGone} />}
    </SettingsPage>
  );
}

function Data({ onGone }: { onGone: (me: Me) => void }) {
  const [asking, setAsking] = useState<"data" | "account" | null>(null);
  const security = useLoad<{ phone: boolean }>("/account/security");
  const close = () => setAsking(null);
  return (
    <>
      <Group title="What is kept">
        <Line
          name="Your answers"
          about="On this Pevok, until you delete them. Whoever runs the server could open its database"
        />
        <Line name="AI" about="None reads your answers" />
      </Group>
      <Group title="Take it with you">
        <Line name="Everything you wrote" about="Practices and saved answers, in one file">
          <Do
            doing="Preparing"
            done="Your data is downloaded"
            work={async () => download("pevok-my-practice.json", await api.get<object>("/data"))}
          >
            Download
          </Do>
        </Line>
      </Group>
      <Group title="Delete">
        <Line name="All practices and saved answers" about="Your account stays">
          <button className="b bad" onClick={() => setAsking("data")}>
            Delete Data
          </button>
        </Line>
        <Line name="Your account" about="Everything goes, for good">
          <button className="b bad" disabled={!security.data} onClick={() => setAsking("account")}>
            Delete Account
          </button>
        </Line>
      </Group>
      {asking === "data" && (
        <Dialog title="Delete everything you wrote?" onClose={close}>
          <p>All practices and saved answers go for good. We cannot bring them back.</p>
          <div className="row">
            <Do
              className="b p"
              doing="Deleting"
              done="Your data is deleted"
              work={async () => {
                await api.remove("/data");
                close();
              }}
            >
              Delete Data
            </Do>
            <button className="b g" onClick={close}>
              Keep It
            </button>
          </div>
        </Dialog>
      )}
      {asking === "account" && security.data && (
        <Dialog title="Delete your account?" onClose={close}>
          <p>Your account, practices and saved answers go for good.</p>
          <Prove
            phone={security.data.phone}
            button="Delete Account"
            doing="Deleting"
            onSend={async (proof) => {
              await api.post("/account/delete", proof);
              say("Your account is deleted");
              onGone({ email: null, name: "", account: "none", signed_in: false });
            }}
          />
        </Dialog>
      )}
    </>
  );
}
