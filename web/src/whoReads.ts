const COMPANIES: Record<string, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  google_genai: "Google",
  openrouter: "OpenRouter",
};

/** An address that only works inside a building or on one computer. */
const INSIDE =
  /^([^.:]+|127\..*|10\..*|192\.168\..*|172\.(1[6-9]|2\d|3[01])\..*|.*\.(local|internal))$/;

function outside(ai: string): string | null {
  if (ai === "ollama") return null;
  if (!ai.startsWith("own:")) return COMPANIES[ai] ?? ai;
  const host = ai.slice(4);
  return INSIDE.test(host) ? null : `an AI server at ${host}`;
}

/** What a candidate agrees to: the AI that reads their answers, and the one that may take over. */
export function whoReads(ai: string[]): string {
  const [first, second] = [...new Set(ai.map(outside))];
  const main = first
    ? `My answers are sent to ${first}.`
    : "An AI model run by the company reads my answers.";
  if (second === undefined) return main;
  const then = second
    ? `they are sent to ${second} instead.`
    : "an AI model run by the company reads them instead.";
  return `${main} If it is not working, ${then}`;
}
