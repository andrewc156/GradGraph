import { test, expect } from "@playwright/test";

test("sample move, compare, restore, recover from a hard deadline", async ({
  page,
}) => {
  if (process.env.GRADGRAPH_SCREENSHOT) {
    await page.setViewportSize({ width: 1440, height: 1142 });
  }
  await page.goto("/");
  await page.getByRole("button", { name: "Try a sample student" }).click();
  const finish = page.getByTestId("finish");
  await expect(finish).toHaveText("Fall 2027");
  await expect(page.getByText("MW 09:00", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Move CS 3305 to summer" }).click();
  await expect(finish).toHaveText("Spring 2028");
  await expect(page.locator("article.moved")).toHaveCount(4);
  if (process.env.GRADGRAPH_SCREENSHOT) {
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: "../../docs/move.png", animations: "disabled" });
  }
  await page.getByRole("button", { name: /Original Fall/ }).click();
  await expect(finish).toHaveText("Fall 2027");
  await page.getByRole("button", { name: "Restore original" }).click();
  const move = page.getByLabel("Move CS 3305", { exact: true });
  await move.focus();
  await move.press("Enter");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("button", { name: "Summer 2027", exact: true }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(finish).toHaveText("Spring 2028");
  await page.getByRole("button", { name: "Restore original" }).click();
  await page.getByLabel("Require starts").check();
  await expect(finish).toHaveText("Spring 2028");
  await page.getByLabel("Finish by").selectOption({ label: "Fall 2027" });
  await expect(finish).toHaveText("No feasible plan");
  await expect(page.getByText(/restores a Fall 2027/)).toBeVisible();
  await page.getByRole("button", { name: "Allow early starts" }).click();
  await expect(finish).toHaveText("Fall 2027");
});
