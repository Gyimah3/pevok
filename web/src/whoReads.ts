const COMPANIES: Record<string, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  google_genai: "Google",
  openrouter: "OpenRouter",
  "ollama-cloud": "Ollama's cloud",
  // Its address was taken off the server after the candidate was invited.
  own: "an AI server the company chose",
};

const PART = "(25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)";
/** Addresses that only work inside a building or on one computer. Anything unclear is outside. */
const INSIDE = [
  new RegExp(`^(10|127)(\\.${PART}){3}$`),
  new RegExp(`^(192\\.168|172\\.(1[6-9]|2\\d|3[01]))(\\.${PART}){2}$`),
  /^(::1|(f[cd][\da-f]{2}|fe[89ab][\da-f]):[\da-f:]+)$/,
  // A name without a dot. One that starts with a digit may be an address in disguise.
  /^[a-z][\w-]*$/,
  /^[\w.-]+\.(local|internal|localhost|lan|home\.arpa)$/,
];

function outside(ai: string): string | null {
  if (ai === "ollama") return null;
  if (!ai.startsWith("own:")) return COMPANIES[ai] ?? ai;
  const host = ai.slice(4);
  return INSIDE.some((kind) => kind.test(host)) ? null : `an AI server at ${host}`;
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
