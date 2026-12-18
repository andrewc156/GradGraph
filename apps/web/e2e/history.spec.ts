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

test("an unavailable degree retains its KSU link and never changes the catalog on record", async ({
  page,
}) => {
  await page.route("**/catalogs", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    for (const row of [data[0], data.at(-1)])
      Object.assign(row, {
        available: false,
        version: null,
        pathways: {},
        coverage: {},
        sources: [],
        notes: ["Evidence unavailable for the " + row.year + " catalog."],
      });
    await route.fulfill({ response, json: data });
  });
  await page.route("**/catalogs/2026-2027", (route) =>
    route.fulfill({ status: 404, json: { detail: "Catalog unavailable" } }),
  );
  await page.route("**/audit", (route) =>
    route.request().postDataJSON().year === "2026-2027"
      ? route.fulfill({
          status: 422,
          json: { detail: [{ loc: ["request"], msg: "Missing edition" }] },
        })
      : route.continue(),
  );
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  const selected = page.getByLabel("Catalog on record");
  await expect(selected).toHaveValue("2026-2027");
  const current = page.getByRole("link", {
    name: "2026-2027 KSU requirements",
  });
  await expect(current).toBeVisible({ timeout: 4000 });
  await expect(current).toHaveAttribute(
    "href",
    /program.php\?catoid=84&poid=11680/,
  );
  await expect(
    page.getByText("Evidence unavailable for the 2026-2027 catalog."),
  ).toBeVisible();
  await expect(
    page.getByRole("progressbar", { name: "Posted degree credit" }),
  ).toHaveCount(0);
  await selected.selectOption("2025-2026");
  await expect(
    page.getByRole("progressbar", { name: "Posted degree credit" }),
  ).toBeVisible();
  await page.getByText("Unavailable catalogs (2)").click();
  await expect(
    page.getByRole("link", { name: "2016-2017 KSU requirements" }),
  ).toHaveAttribute("href", /catoid=29&poid=3354/);
  await expect(selected).toHaveValue("2025-2026");
});
