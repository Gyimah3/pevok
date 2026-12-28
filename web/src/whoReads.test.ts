import { expect, test } from "vitest";
import { whoReads } from "./whoReads";

const OWN_AND_OPENAI =
  "An AI model run by the company may read my answers. They may also be sent to OpenAI.";

test.each([
  [["openai"], "My answers are sent to OpenAI."],
  [["ollama"], "An AI model run by the company reads my answers."],
  [["ollama-cloud"], "My answers are sent to Ollama's cloud."],
  [["own:192.168.1.5"], "An AI model run by the company reads my answers."],
  [["own:vllm"], "An AI model run by the company reads my answers."],
  [["own:ai.example.com"], "My answers are sent to an AI server at ai.example.com."],
  [["openai", "google_genai"], "My answers may be sent to OpenAI and Google."],
  [
    ["ollama-cloud", "own:ai.example.com"],
    "My answers may be sent to Ollama's cloud and an AI server at ai.example.com.",
  ],
  // Either may become the main one later, so the order changes nothing here.
  [["ollama", "openai"], OWN_AND_OPENAI],
  [["openai", "own:vllm"], OWN_AND_OPENAI],
  // The address of the company's server is not set any more.
  [["own"], "My answers are sent to an AI server the company chose."],
  // Both are the company's own, so there is nothing more to agree to.
  [["ollama", "own:localhost"], "An AI model run by the company reads my answers."],
])("candidates are told who reads their answers: %s", (ai, words) => {
  expect(whoReads(ai)).toBe(words);
});

test.each([
  "10.0.0.5",
  "127.0.0.1",
  "192.168.255.255",
  "172.16.0.1",
  "172.31.9.9",
  "::1",
  "fd12:3456::1",
  "fc00::1",
  "fe80::1",
  "febf::1",
  "gpu-box",
  "ai.local",
  "ai.acme.internal",
  "ai.localhost",
  "ai.lan",
  "ai.home.arpa",
])("%s is inside the company", (host) => {
  expect(whoReads([`own:${host}`])).toBe("An AI model run by the company reads my answers.");
});

test.each([
  "10.example.com",
  "127.evil.com",
  "192.168.attacker.net",
  "10.0.0.5.nip.io",
  "172.16.evil.com",
  "172.15.0.1",
  "172.32.0.1",
  "192.169.0.1",
  "10.0.0.256",
  "10.0.0.1.1",
  "10.1",
  // Some computers read a leading zero as another number.
  "012.0.0.1",
  // The same address as 8.8.8.8.
  "134744072",
  "0x08080808",
  "ai.local.evil.com",
  "ailan.com",
  "home.arpa.evil.com",
  "2001:db8::1",
  "::ffff:8.8.8.8",
  "fec0::1",
  "fd::1",
  "8.8.8.8",
])("%s may be outside, so candidates see it", (host) => {
  expect(whoReads([`own:${host}`])).toBe(`My answers are sent to an AI server at ${host}.`);
});
