import { test, expect } from "@playwright/test";
import { noSidewaysScroll } from "./helpers";

test("sign-in help looks interactive before hover and opens by keyboard or touch", async ({
  page,
}, info) => {
  await page.goto("/hire");
  const help = page.locator("summary").filter({ hasText: "Cannot sign in?" });
  const instructions = page.getByText(/Lost your phone/);
  await expect(help).toBeVisible();
  await expect(help.locator("svg")).toBeVisible();
  await expect(help).toHaveCSS("text-decoration-line", "underline");
  await expect(instructions).toBeHidden();
  await page.screenshot({ path: info.outputPath("closed.png"), fullPage: true });
  await help.focus();
  await page.keyboard.press("Enter");
  await expect(instructions).toBeVisible();
  await expect(help.locator("svg")).toHaveCSS("rotate", "180deg");
  await noSidewaysScroll(page);
  await page.screenshot({ path: info.outputPath("open.png"), fullPage: true });
  if (info.project.name === "phone") await help.tap();
  else await help.click();
  await expect(instructions).toBeHidden();
});
