import { expect, test } from "vitest";
import { explain, Refused } from "./api";

test.each(["key", "model", "money", "busy", "unreachable", "format", "unknown"])(
  "trouble with an AI says what is wrong and what to do: %s",
  (trouble) => {
    expect(explain(new Refused(`ai_${trouble}`, 0))).toMatch(/^[^.]+\. [^.]+\.( [^.]+\.)?$/);
  },
);
