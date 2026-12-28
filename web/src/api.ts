/** What both sides know about the person signing in. */
export interface Who {
  email: string | null;
  /** What the person still has to do for their account. */
  account: "none" | "authenticator" | "codes" | "ready";
  signed_in: boolean;
}

export interface Info extends Who {
  title: string;
  company: string;
  minutes: number;
  questions: number;
  checks: string[];
  /** Who may read the answers to word follow-ups. Empty when no AI does. */
  ai: string[];
  status: "ready" | "started" | "finished";
  agreed: boolean;
  extra_time: boolean;
  person_asked: boolean;
  email: string;
  /** Empty until a person decided and the candidate is signed in. */
  decision: { forward: boolean; message: string } | null;
  /** Answers are deleted this many days after the end. Empty when nobody set a day. */
  keep_days: number | null;
  /** Whether a person at the company may watch while the candidate answers. */
  watch: boolean;
  /** Where the company's logo is, if it has one. */
  logo: string | null;
}

export interface Authenticator {
  key: string;
  link: string;
  picture: string;
}

export class LinkEnded extends Error {}

/** The server said no, for a reason the person can do something about. */
export class Refused extends Error {
  constructor(
    readonly code: string,
    /** Seconds until another try is allowed. */
    readonly wait: number,
  ) {
    super(code);
  }
}

type Method = "GET" | "POST" | "PUT" | "DELETE";

/** One side's requests. The key or header is added to each of them. */
export class Api {
  constructor(
    private base: string,
    private headers: Record<string, string>,
  ) {}

  get = <T>(path: string) => this.call<T>("GET", path);
  post = <T>(path: string, body?: object) => this.call<T>("POST", path, body);
  put = <T>(path: string, body: object) => this.call<T>("PUT", path, body);
  /** Sends a file as it is. */
  send = <T>(path: string, file: Blob) => this.call<T>("PUT", path, file);
  remove = (path: string) => this.call<null>("DELETE", path);

  private async call<T>(method: Method, path: string, body?: object): Promise<T> {
    const response = await fetch(this.base + path, {
      method,
      headers: {
        ...this.headers,
        "Content-Type": body instanceof Blob ? body.type : "application/json",
      },
      body: body instanceof Blob ? body : body && JSON.stringify(body),
    });
    if (response.status === 204) return null as T;
    if (response.ok) return (await response.json()) as T;
    if (response.status === 401) throw new LinkEnded();
    if (response.status < 500) {
      const { detail } = (await response.json()) as { detail: string };
      throw new Refused(detail, Number(response.headers.get("Retry-After") ?? 0));
    }
    throw new Error(`The server answered ${response.status}`);
  }
}

export const candidateApi = (key: string) =>
  new Api("/api/candidate", { Authorization: `Bearer ${key}` });

export const download = (name: string, content: object) =>
  saveFile(name, JSON.stringify(content, null, 2), "application/json");

/** Saves words as a file on this device. */
export function saveFile(name: string, words: string, type: string) {
  const file = new Blob([words], { type });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = name;
  link.click();
  // Give the browser time to start before the address goes away.
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

const minutes = (seconds: number) =>
  seconds <= 60 ? `${seconds} seconds` : `${Math.ceil(seconds / 60)} minutes`;

/** What to say when something did not work. */
export function explain(error: unknown): string {
  if (error instanceof LinkEnded) return "This link has ended. Ask for a new one.";
  if (!(error instanceof Refused)) return "That did not work. Check your connection and try again.";
  switch (error.code) {
    case "missing_guidance":
      return "Describe what you want to change in this question.";
    case "missing_title":
      return "What job are you hiring for?";
    case "missing_field":
      return "Which field or team is this role in?";
    case "missing_work":
      return "What will this person actually do? Describe a task or decision in at least 30 characters.";
    case "missing_priorities":
      return "What must the person demonstrate? Give an example of good work.";
    case "need_follow_ups":
      return "Allow at least one follow-up for Let AI run it.";
    case "model_changed":
      return "The Main AI changed. Check the new model before trying again.";
    case "plan_too_long":
      return "Allow more time or fewer follow-ups so each opening has at least 30 seconds.";
    case "too_many_areas":
      return "Six questions is the most for one plan.";
    case "incomplete_area":
      return "Complete the skill, reason, question, evidence and follow-up for every area.";
    case "private_question":
      return "This plan mentions personal circumstances. Keep the questions and evidence focused on the work.";
    case "beginner_question":
      return "This role is open to beginners. Use a scenario that does not require a previous job.";
    case "duplicate_question":
      return "Two areas have the same opening question. Change one of them.";
    case "same_question":
      return "The AI repeated an opening. Your existing questions are unchanged.";
    case "weak_password":
      return "Use at least 12 characters, with at least 5 different ones, and not your email.";
    case "wrong_sign_in":
      return "The password or the code is wrong, or the code was already used. Try the newest code.";
    case "wrong_code":
      return "That code is wrong or too old. Try the newest one.";
    case "locked":
      return `Too many tries. Wait ${minutes(error.wait)}, then try again.`;
    case "changed_elsewhere":
      return "Someone else changed this. Reload the page to see it.";
    case "already_used":
      return "People were invited with these questions, so they cannot be deleted.";
    case "already_started":
      return "This person has already started, so the link stays open.";
    case "https_required":
      return "Open Pevok over HTTPS or on localhost to change keys.";
    case "server_key":
      return "This key is set on the server. Ask the person running Pevok to change it.";
    case "check_ai":
      return "The AI connection needs a fresh test before you can make this link.";
    case "no_ai_key":
      return "This server has no key for that AI yet. Use Add Model to connect it.";
    case "ollama_elsewhere":
      return "Pevok cannot use Ollama's cloud through an Ollama on another computer. Choose another model.";
    case "ai_limit":
      return "This month's AI limit is used up. Raise it first.";
    case "ai_key":
      return "The provider refused the key. Check it and try again.";
    case "ai_model":
      return "The provider does not know this model. Check its name.";
    case "ai_money":
      return "The AI provider reported a billing or credit problem. Check billing and available credit, then test again.";
    case "ai_busy":
      return "The provider is busy or has a fault. Try again in a minute.";
    case "ai_unreachable":
      return "No answer in time. Check that the AI is running and that this server can reach it.";
    case "ai_format":
      return "This model answered, but not in the form we need. Try a stronger model.";
    case "ai_unknown":
      return "The AI did not work, and did not say why. Try another model.";
    case "unfair_hint":
      return "We cannot use that. Ask about the work, not about the person, and ask one thing.";
    case "no_ai":
      return "No AI takes part in this interview, so nobody can use a hint.";
    case "no_room":
      return "There is no follow-up left for this question. Try again at the next one.";
    case "next_question":
      return "They are at the next question now. Send it again if it still fits.";
    case "enough_hints":
      return "Three hints is the most for one question. Try again at the next one.";
    case "account_exists":
      return "This email already has an account. Sign in instead.";
    case "time_up":
      return "The time was up, so this answer was not saved.";
    case "too_many":
      return "You have reached the most this server keeps. Delete something first.";
    case "not_a_picture":
      return "We cannot use that file. Choose a PNG, JPEG or WebP picture.";
    case "not_finished":
      return "This is not finished yet.";
    case "bad_request":
      return "Something you typed is not valid. Check it and try again.";
    default:
      return "Something changed. Reload this page and try again.";
  }
}

/** Names a message, so sending it twice saves it once. `randomUUID` is missing without https. */
export function newId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}
