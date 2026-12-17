import { test, expect } from "@playwright/test";

test("attendance, changed major and historical pathways never replace the record", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Catalog on record").selectOption("2024-2025");
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  const results = page.getByRole("region", { name: "Catalog results" });
  await expect(results.locator("tbody tr")).toHaveCount(11);
  for (const year of ["2024-2025", "2025-2026", "2026-2027"])
    await page.getByRole("checkbox", { name: year }).check();
  await page.getByLabel("My enrollment history is complete").check();
  const row = (y: string) =>
    results.getByRole("row", { name: "Compare " + y + " with record" });
  await expect(row("2019-2020")).toContainText("Hypothetical only");
  await expect(row("2024-2025")).toContainText("Current record");
  await expect(row("2025-2026")).toContainText("Potentially eligible");
  await page.getByText("Major changes, readmission and exceptions").click();
  await page.getByLabel("Latest major change").selectOption("2026-2027");
  await expect(row("2025-2026")).toContainText("Hypothetical only");
  await page.getByLabel("Pathway").selectOption("ai");
  await expect(row("2019-2020")).toContainText("Pathway unavailable");
  await page.getByLabel(/Compare general electives/).check();
  await expect(row("2019-2020")).toContainText("General alternative");
  await row("2019-2020").getByRole("button").click();
  await expect(
    page.getByText("Additional hours", { exact: false }),
  ).toBeVisible();
  await expect(page.getByLabel("Catalog on record")).toHaveValue("2024-2025");
});
