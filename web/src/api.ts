export interface Info {
  title: string;
  company: string;
  minutes: number;
  questions: number;
  checks: string[];
  ai: string | null;
  status: "ready" | "started" | "finished";
  agreed: boolean;
  extra_time: boolean;
  person_asked: boolean;
  email: string;
  /** What the candidate still has to do for their account. */
  account: "none" | "authenticator" | "codes" | "ready";
  signed_in: boolean;
}

export interface Authenticator {
  key: string;
  link: string;
  picture: string;
}

export class LinkEnded extends Error {}

/** The server said no, for a reason the candidate can do something about. */
export class Refused extends Error {
  constructor(
    readonly code: string,
    /** Seconds until another try is allowed. */
    readonly wait: number,
  ) {
    super(code);
  }
}

async function call<T>(key: string, method: "GET" | "POST", path: string, body?: object) {
  const response = await fetch(`/api/candidate${path}`, {
    method,
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  if (response.ok) return (await response.json()) as T;
  if (response.status === 401) throw new LinkEnded();
  if (response.status < 500) {
    const { detail } = (await response.json()) as { detail: string };
    throw new Refused(detail, Number(response.headers.get("Retry-After") ?? 0));
  }
  throw new Error(`The server answered ${response.status}`);
}

export const get = <T>(key: string, path: string) => call<T>(key, "GET", path);
export const post = <T>(key: string, path: string, body?: object) =>
  call<T>(key, "POST", path, body);

const minutes = (seconds: number) =>
  seconds <= 60 ? `${seconds} seconds` : `${Math.ceil(seconds / 60)} minutes`;

/** What to tell the candidate when something did not work. */
export function explain(error: unknown): string {
  if (error instanceof LinkEnded) return "This link has ended. Ask the company for a new one.";
  if (!(error instanceof Refused)) return "That did not work. Check your connection and try again.";
  switch (error.code) {
    case "weak_password":
      return "Use at least 12 characters, with at least 5 different ones, and not your email.";
    case "wrong_sign_in":
      return "The password or the code is wrong, or the code was already used. Try the newest code.";
    case "wrong_code":
      return "That code is wrong or too old. Try the newest one.";
    case "locked":
      return `Too many tries. Wait ${minutes(error.wait)}, then try again.`;
    default:
      return "Something changed. Reload this page and try again.";
  }
}
