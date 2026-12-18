import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

async function open(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Try a 93-credit record" }).click();
  const finish = page.locator(".plan-summary h2");
  await expect(finish).toHaveText("Fall 2027", { timeout: 10000 });
  return finish;
}

test("full degree plan, evidence, keyboard pin, original and checked deadline repair", async ({
  page,
}) => {
  const finish = await open(page);
  await expect(page.getByText("27 credits left")).toBeVisible();
  await expect(page.getByText("1 / 3 terms timed")).toBeVisible();
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  const detail = page.getByRole("dialog");
  await expect(detail).toContainText("MATH 2345");
  await expect(detail).toContainText("CPE 3000");
  await expect(detail).toContainText("SYN-01");
  await page.keyboard.press("Escape");
  const move = page.getByLabel("Move CS 3305", { exact: true });
  await move.focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("button", { name: "Summer 2027", exact: true }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(finish).toHaveText("Spring 2028");
  await page.getByRole("button", { name: /Original Fall 2027/ }).click();
  await expect(finish).toHaveText("Fall 2027");
  await expect(page.getByLabel("Move CS 3305")).toHaveCount(0);
  await page.getByRole("button", { name: "Restore original" }).click();
  await page.getByText("Class preferences", { exact: true }).click();
  await page.getByLabel("Require this start or later").check();
  await expect(finish).toHaveText("Spring 2028");
  await page.getByLabel("Finish by (deadline)").selectOption("Fall 2027");
  await expect(
    page.getByText("No feasible plan inside this horizon"),
  ).toBeVisible({ timeout: 10000 });
  await page
    .getByRole("button", { name: /Prefer later starts without a hard cutoff/ })
    .click();
  await expect(finish).toHaveText("Fall 2027");
  await expect(
    page.getByLabel("Require this start or later"),
  ).not.toBeChecked();
});

test("academic standing changes the summer limit and the earliest finish", async ({
  page,
}) => {
  const finish = await open(page);
  await page.locator("summary").filter({ hasText: "Term overrides" }).click();
  await page.getByLabel("Term to adjust").selectOption("Summer 2027");
  const standing = page.getByLabel("Academic standing for this term");
  await standing.selectOption("warning");
  await expect(finish).toHaveText("Spring 2028", { timeout: 10000 });
  await expect(
    page.getByRole("button", { name: /Summer 2027.*Academic warning/ }),
  ).toBeVisible();
  await standing.selectOption("");
  await expect(finish).toHaveText("Fall 2027", { timeout: 10000 });
});

test("dated week has real exceptions, a conflicting CRN and a retained pin", async ({
  page,
}) => {
  await open(page);
  await page.getByRole("button", { name: "Week", exact: true }).click();
  await page.getByLabel("Week of").selectOption("2027-03-08");
  await expect(
    page.getByText("No meetings or shifts this week."),
  ).toBeVisible();
  await page.getByLabel("Next week").click();
  await expect(page.locator(".week-calendar")).toContainText("09:00");
  await expect(page.locator(".week-calendar")).toContainText("Marietta job");
  await page.getByLabel("CRN for CS 3305").selectOption("SYN-02");
  await page.getByRole("button", { name: "Lock SYN-02 and recompute" }).click();
  await expect(
    page.getByText("No feasible plan inside this horizon"),
  ).toBeVisible({ timeout: 10000 });
  await page.getByRole("button", { name: "Restore original" }).click();
  await page.getByRole("button", { name: "Lock SYN-01 and recompute" }).click();
  await page
    .getByRole("button", { name: "Release SYN-01 and recompute" })
    .click();
  await expect(
    page.getByRole("button", { name: "Lock SYN-01 and recompute" }),
  ).toBeVisible();
  await page
    .locator(".week-header")
    .getByLabel("Term")
    .selectOption("Summer 2027");
  await expect(page.getByText(/Partial schedule/)).toBeVisible();
  await expect(page.locator(".week-view")).toContainText("No verified section");
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await page.getByLabel("Move CS 3305").click();
  await expect(page.getByRole("button", { name: "Release pin" })).toBeVisible();
});

test("preview section file before applying and discard invalid imports", async ({
  page,
}) => {
  await open(page);
  await page.locator(".section-import > summary").click();
  const upload = page.getByLabel("Import sections");
  await upload.setInputFiles({
    name: "bad.json",
    mimeType: "application/json",
    buffer: Buffer.from("{}"),
  });
  await expect(page.getByText(/Invalid section file/)).toBeVisible();
  await upload.setInputFiles(path.resolve("../../fixtures/sections.csv"));
  await expect(page.getByText("Review before applying")).toBeVisible();
  await expect(
    page.getByText("Synthetic · Synthetic lecture and lab"),
  ).toBeVisible();
  await expect(page.getByText("Section listed · SYN-01")).toBeVisible();
  await page.getByRole("button", { name: "Replace schedule" }).click();
  await expect(page.getByText("Section listed · SYN-01")).toHaveCount(0);
  await page.getByRole("button", { name: "Restore original" }).click();
  await expect(page.getByText("Section listed · SYN-01")).toBeVisible();
});

test("documented approvals require evidence and scope", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByText(/Approvals \(0\)/).click();
  await page.getByRole("button", { name: "Add approval" }).click();
  await page.getByLabel("Courses to use").fill("CS 1301");
  await page.getByLabel("Courses replaced").fill("CSE 1321, CSE 1321L");
  await page
    .getByRole("combobox", { name: "Status", exact: true })
    .selectOption("documented");
  await page.getByRole("button", { name: "Save approval" }).click();
  await expect(page.getByText(/Cite the decision/)).toBeVisible();
  await page.getByLabel(/Evidence \(required/).fill("Synthetic test decision");
  await page.getByRole("button", { name: "Save approval" }).click();
  await expect(
    page.getByText("Degree substitution · Documented"),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Remove Degree substitution 1" })
    .click();
  await expect(page.getByText(/Approvals \(0\)/)).toBeVisible();
});
