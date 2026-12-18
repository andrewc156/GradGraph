import { test, expect } from "@playwright/test";

test("a whole transcript, distinct grade rules and missing concentration slots", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Load 120-credit example" }).click();
  await expect(page.getByText("120 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await expect(
    page.getByText(/credits applied · Coursework complete/),
  ).toBeVisible();
  await page.getByText("T · Technology and science", { exact: true }).click();
  await page.getByText("Additional one-credit lab option").click();
  await expect(page.getByText(/Additional labs ·/)).toContainText("CSE 1321L");
  await expect(
    page.getByText(/Seven hours leave no science surplus/),
  ).toBeVisible();
  await page.getByText("Laboratory science surplus", { exact: true }).click();
  await expect(
    page.getByText(/One surplus credit from core.science/),
  ).toBeVisible();
  await page.getByLabel("Pathway").selectOption("ai");
  await expect(page.getByText(/15 credits remaining/)).toBeVisible();
  await page.getByText(/AI 3642 · Artificial Intelligence/).click();
  await expect(
    page
      .getByText(/Minimum grade C/)
      .filter({ visible: true })
      .first(),
  ).toBeVisible();
});
test("preview before apply, remove and undo", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nCSE1321L,Fall 2026,1,B,KSU,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("1 / 120 applied")).toBeVisible();
  await page.locator(".record-editor summary").first().click();
  const source = page.getByRole("link", { name: /KSU course entry/ });
  await expect(source).toHaveAttribute(
    "href",
    /^https:\/\/soar\.kennesaw\.edu\/.+#page=\d+$/,
  );
  await expect(source).toContainText(
    "Programming and Problem Solving I Laboratory",
  );
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("1 / 120 applied")).toBeVisible();
});
