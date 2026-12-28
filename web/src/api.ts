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
}

export class LinkEnded extends Error {}

export async function call(key: string, path: "" | "/agree" | "/person", body?: object) {
  const response = await fetch(`/api/candidate${path}`, {
    method: path ? "POST" : "GET",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  if (response.status === 401) throw new LinkEnded();
  if (!response.ok) throw new Error(`The server answered ${response.status}`);
  return (await response.json()) as Info;
}
