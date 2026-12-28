import type { ReactNode } from "react";
import type { Api } from "../api";
import { Page } from "./parts";
import { SignInSettings } from "./security";
import { Group, Line, ThemeChoice, Words } from "./settings";

/** What belongs to the person signed in, whichever side they use. */
export function AccountPage<M extends { name: string; email: string | null }>({
  api,
  me,
  onMe,
  about,
  children,
}: {
  api: Api;
  me: M;
  onMe: (me: M) => void;
  about: string;
  /** What only this side has. */
  children?: ReactNode;
}) {
  return (
    <Page title="Account Settings" about={about} className="account">
      <Group title="Name">
        <Words
          name="Your name"
          value={me.name}
          maxLength={100}
          autoComplete="name"
          onSave={async (name) => onMe(await api.put<M>("/account/name", { name }))}
        />
      </Group>
      <Group title="Email">
        <Line about={me.email} />
      </Group>
      <SignInSettings api={api} />
      <Group title="Appearance">
        <Line name="Theme" about="Only on this device">
          <ThemeChoice />
        </Line>
      </Group>
      {children}
    </Page>
  );
}
