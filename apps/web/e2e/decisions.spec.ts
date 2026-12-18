import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Try a 93-credit record" }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027", {
    timeout: 12000,
  });
});

test("a timed delay traces actual rule IDs and is carried to advising", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  const proof = page
    .getByRole("dialog")
    .getByRole("list", { name: "Registration evidence" });
  await expect(proof).toContainText(
    "MATH 2345 · Summer 2023 · A · Posted · Prior term · C minimum",
  );
  await expect(proof).toContainText("CSE 1322L · Spring 2023 · B · Posted");
  await page.getByRole("button", { name: "View dependency graph" }).click();
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Registration evidence" }),
  ).toContainText("MATH 2345 · Summer 2023 · A · Posted");
  await expect(page.getByText(/Direct links/)).toBeVisible();
  await page.getByRole("button", { name: "Test a delay" }).click();
  const result = page.locator(".measured");
  await expect(result).toContainText("+1 calendar term", { timeout: 10000 });
  await expect(result).toContainText("registration.2026-27.CS3502");
  await expect(result).toContainText("registration.2026-27.CS4850");
  await expect(page.getByText("Measured delay chain")).toBeVisible();
  await page.getByRole("button", { name: "Full plan graph" }).click();
  await page.getByRole("button", { name: "Text view" }).click();
  await expect(page.locator(".dependency-list")).toContainText("CS 4850");
  await page.getByLabel("Course to inspect").selectOption("ENGL 1101");
  await expect(
    page.getByRole("link", { name: /ENGL 1101 .*PDF/ }),
  ).toHaveAttribute("href", /#page=968$/);
  await page.getByLabel("Course to inspect").selectOption("CS 4308");
  await expect(page.getByText("Measured delay chain")).not.toBeVisible();
  await page.getByRole("button", { name: "Forbid this placement" }).click();
  await expect(result).toContainText("0 calendar terms", { timeout: 10000 });
  await page.getByLabel("Course to inspect").selectOption("CS 4850");
  await page.getByLabel("Term to test").selectOption("Summer 2027");
  await page.getByRole("button", { name: "Why not in Summer 2027?" }).click();
  await expect(result).toContainText(
    "CS 3502 (C or better) before this course",
  );
  await expect(result).toContainText("KSU marks a dash");
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await expect(page.locator(".advising-sheet")).toContainText("CS 3305");
  await expect(page.locator(".advising-sheet")).toContainText(
    "+1 calendar term",
  );
  await expect(page.locator(".advising-sheet")).toContainText(
    "0 calendar terms",
  );
});

for (const [action, restriction] of [
  ["Test a delay", "Request CS 3305 after Spring 2027"],
  ["Forbid this placement", "Forbid CS 3305 in Spring 2027"],
]) {
  test(
    action + " can be applied and released without restoring the whole plan",
    async ({ page }) => {
      await page.getByRole("button", { name: "Details for CS 3305" }).click();
      await page.getByRole("button", { name: "View dependency graph" }).click();
      await page.getByRole("button", { name: action }).click();
      await page.getByRole("button", { name: "Try tested settings" }).click();
      await page.getByRole("button", { name: "Plan", exact: true }).click();
      await expect(page.locator(".plan-summary h2")).toHaveText("Spring 2028");
      await page
        .locator("summary")
        .filter({ hasText: "Course choices" })
        .click();
      await page
        .getByRole("button", { name: "Remove choice · " + restriction })
        .click();
      await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
      await expect(page.getByText(restriction, { exact: true })).toHaveCount(0);
    },
  );
}

test("compare against all catalogs without electing a different edition", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  const table = page.getByRole("region", { name: "Catalog results" });
  await page
    .getByRole("button", { name: "Compare projected finishes" })
    .click();
  const year = (year: string) =>
    table.getByRole("row", { name: "Compare " + year + " with record" });
  await expect(year("2026-2027")).toContainText("Fall 2027", {
    timeout: 25000,
  });
  await expect(year("2026-2027")).toContainText("2 conditional terms");
  await expect(year("2021-2022")).toContainText("Spring 2028");
  await expect(year("2016-2017")).toContainText("More evidence needed");
  await expect(year("2016-2017")).toContainText("Needs confirmation");
  await expect(page.getByLabel("Catalog on record")).toHaveValue("2026-2027");
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
});

test("compare fewer trips and a smaller peak only inside a chosen deadline", async ({
  page,
}) => {
  const compare = page.getByRole("button", { name: "Compare objectives" });
  await expect(compare).toBeDisabled();
  await page.getByLabel("Finish by (deadline)").selectOption("Spring 2028");
  await compare.click();
  const result = page.locator(".alternative").filter({ hasText: "Balanced" });
  await expect(result).toContainText("3 fewer credits at peak", {
    timeout: 20000,
  });
  await expect(result).toContainText(
    "Timing comparisons omit unknown sections",
  );
  await result.getByRole("button", { name: "Try Balanced" }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Spring 2028");
  await expect(page.getByText("Lowest peak within the deadline")).toBeVisible();
  await page.getByRole("button", { name: "Restore original" }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
});

test("why not this term names both blocked sections without the work label", async ({
  page,
}) => {
  await page.getByText("Class preferences", { exact: true }).click();
  await page.getByLabel("Require this start or later").check();
  await expect(page.locator(".plan-summary h2")).toHaveText("Spring 2028");
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  await page.getByRole("button", { name: "View dependency graph" }).click();
  await page.getByLabel("Term to test").selectOption("Spring 2027");
  await page.getByRole("button", { name: "Why not in Spring 2027?" }).click();
  const result = page.locator(".measured");
  await expect(result).toContainText(
    "SYN-01 starts at 09:00, before the 10:00 limit",
  );
  await expect(result).toContainText("SYN-02 overlaps a fixed commitment");
  await expect(result).not.toContainText("Marietta job");
});

test("Fewer trips preserves coverage and separates unknown hours from campus days", async ({
  page,
}) => {
  await page.getByLabel("Finish by (deadline)").selectOption("Spring 2028");
  await page
    .getByRole("combobox", { name: "Objective", exact: true })
    .selectOption("trips");
  await expect(page.locator(".plan-summary")).toContainText(
    "Fewest known campus days",
  );
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
  await expect(
    page.getByText(/Meeting details are missing for 24 credits/),
  ).toBeVisible();
  await page.getByText("Search and proof", { exact: true }).click();
  const stages = page.locator(".proof-list > div");
  await expect(stages.nth(0)).toContainText("Credits without meeting times");
  await expect(stages.nth(0).locator("b")).toHaveText("24");
  await expect(stages.nth(1)).toContainText("Known campus weekdays");
  await expect(stages.nth(1).locator("b")).toHaveText("4");
  await page.getByRole("button", { name: "Week", exact: true }).click();
  await expect(page.getByLabel("CRN for CS 3305")).toHaveValue("SYN-01");
});

test("published placement combines GPA with one score and separates eCore", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  await page.getByRole("button", { name: "View dependency graph" }).click();
  const picker = page.getByLabel("Course to inspect");
  for (const [code, route, exam] of [
    [
      "MATH 1113",
      "2.80 and either ACT Math 23+ or SAT Math 570+",
      "ALEKS 61 or higher",
    ],
    [
      "MATH 1190",
      "3.20 and either ACT Math 26+ or SAT Math 620+",
      "ALEKS 76 or higher",
    ],
    [
      "MATH 1501",
      "3.20 and either ACT Math 26+ or SAT Math 620+",
      "Confirm with eCore",
    ],
  ]) {
    await picker.selectOption(code);
    const summary = page.getByText("Math placement for " + code, {
      exact: true,
    });
    await summary.focus();
    await page.keyboard.press("Enter");
    const details = page.locator("details[open]").filter({ has: summary });
    await expect(details).toContainText(route);
    await expect(details).toContainText(exam);
    await expect(details).toContainText("Placement adds no credit");
    await expect(details.getByRole("link", { name: /§6.10/ })).toHaveAttribute(
      "href",
      /#page=104$/,
    );
    await expect(details.locator("input")).toHaveCount(0);
  }
});

test("dated registration listings keep old grades and eCore placement distinct", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  await page.getByRole("button", { name: "View dependency graph" }).click();
  const picker = page.getByLabel("Course to inspect");
  const expand = async (code: string) => {
    await picker.selectOption(code);
    const summary = page.getByText("Owl Express listings for " + code, {
      exact: true,
    });
    await expect(summary).toBeVisible();
    const details = page.locator("details").filter({ has: summary });
    await expect(details).not.toHaveAttribute("open", "");
    await summary.focus();
    await page.keyboard.press("Enter");
    return details;
  };
  const programming = await expand("CSE 1322");
  await expect(programming.getByRole("link")).toHaveCount(6);
  const previous = programming.locator("p").filter({ hasText: "Fall 2025" });
  const current = programming.locator("p").filter({ hasText: "Fall 2026" });
  await expect(previous).toContainText("requires B in both");
  await expect(current).toContainText("requires C in both");
  await expect(previous).not.toContainText("Summer 2027");
  const calc = await expand("MATH 1501");
  await expect(calc.getByRole("link")).toHaveCount(3);
  await expect(calc).toContainText("also lists ALEKS 76");
  await expect(calc).toContainText("eCore Orientation");
  await expect(calc.getByRole("link", { name: "Spring 2027" })).toHaveAttribute(
    "href",
    /cat_term_in=202701&crse_numb_in=1501&subj_code_in=MATH/,
  );
  await page.getByLabel("Term to test").selectOption("Spring 2027");
  await page.getByRole("button", { name: "Check eligibility" }).click();
  const review = page.locator(".measured");
  await review
    .getByText("What differs in Spring 2027?", { exact: true })
    .click();
  await expect(
    review.getByText(/general ALEKS table omits MATH 1501/),
  ).toBeVisible();
  const chemistry = await expand("CHEM 1211K");
  await expect(chemistry).toContainText("SAT Math 570 or ACT Math 23");
  await expect(chemistry).toContainText("CHEM 1210 or MATH 1112");
  await expect(chemistry).not.toContainText("ALEKS 76");
});
