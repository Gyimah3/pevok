import { expect, test } from "vitest";
import { whoReads } from "./whoReads";

test.each([
  [["openai"], "My answers are sent to OpenAI."],
  [["ollama"], "An AI model run by the company reads my answers."],
  [["own:192.168.1.5"], "An AI model run by the company reads my answers."],
  [["own:vllm"], "An AI model run by the company reads my answers."],
  [["own:ai.example.com"], "My answers are sent to an AI server at ai.example.com."],
  [
    ["openai", "google_genai"],
    "My answers are sent to OpenAI. If it is not working, they are sent to Google instead.",
  ],
  [
    ["anthropic", "ollama"],
    "My answers are sent to Anthropic. If it is not working, an AI model run by the company reads them instead.",
  ],
  // Both are the company's own, so there is nothing more to agree to.
  [["ollama", "own:localhost"], "An AI model run by the company reads my answers."],
])("candidates are told who reads their answers: %s", (ai, words) => {
  expect(whoReads(ai)).toBe(words);
});
