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

test("an imported summer return keeps its exact term and a later event stays outside the audit", async ({
  page,
}) => {
  const plan = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {
      attended: ["Fall 2024", "Summer 2026", "Fall 2026", "Spring 2027"],
      complete: true,
      readmission: "Summer 2026",
      major_change: "Spring 2027",
    },
    inputs: {
      kind: "degree",
      record: {
        year: "2026-2027",
        branch: "general",
        as_of: "Fall 2026",
        attempts: [
          {
            id: "exam",
            term: "Fall 2018",
            course: "HIST 2111",
            grade: "K",
            credits: 3,
          },
          {
            id: "never",
            term: "Fall 2019",
            course: "HIST 2112",
            grade: "NA",
            credits: 3,
          },
          {
            id: "summer",
            term: "Summer 2021",
            course: "POLS 1101",
            grade: "A",
            credits: 3,
          },
        ],
      },
      settings: { start: "Spring 2027", terms: 1 },
    },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "history.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(plan)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  const year = (y: string) =>
    page.getByRole("checkbox", { name: y, exact: true });
  await expect(year("2025-2026")).toBeChecked();
  await expect(year("2026-2027")).toBeChecked();
  const results = page.getByRole("region", { name: "Catalog results" });
  const row = (y: string) =>
    results.getByRole("row", { name: "Compare " + y + " with record" });
  await expect(row("2024-2025")).toContainText("Hypothetical only");
  await expect(row("2025-2026")).toContainText("Potentially eligible");
  await page.getByText("Major changes, readmission and exceptions").click();
  await expect(
    page.getByRole("combobox", { name: "Readmission", exact: true }),
  ).toHaveValue("Summer 2026");
  await expect(page.getByLabel("Latest major change")).toHaveValue(
    "Spring 2027",
  );
  await page.getByRole("button", { name: "Add years from record" }).click();
  await expect(year("2018-2019")).not.toBeChecked();
  await expect(year("2019-2020")).not.toBeChecked();
  await expect(year("2020-2021")).toBeChecked();
  await expect(
    page.getByLabel("My enrollment history is complete"),
  ).not.toBeChecked();
  await year("2025-2026").uncheck();
  await expect(year("2025-2026")).not.toBeChecked();
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await page.getByRole("button", { name: "Save in this browser" }).click();
  await expect(page.getByText(/Saved on this browser/)).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByRole("button", { name: "Open browser copy" }).click();
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await expect(year("2020-2021")).toBeChecked();
  await expect(year("2025-2026")).not.toBeChecked();
  await page.getByText("Major changes, readmission and exceptions").click();
  await expect(
    page.getByRole("combobox", { name: "Readmission", exact: true }),
  ).toHaveValue("Summer 2026");
});

test("course comparison identifies titles, numbers and documented credit separately", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  const panel = page.locator("#changes");
  const from = panel.getByRole("combobox", { name: "From", exact: true });
  const to = panel.getByRole("combobox", { name: "To", exact: true });
  const filter = panel.getByRole("combobox", { name: "Show", exact: true });
  await from.selectOption("2017-2018");
  await to.selectOption("2018-2019");
  const oldCode = panel
    .locator("summary")
    .filter({ hasText: "CS 3304 and CS 3305" });
  await expect(oldCode).toContainText("Data Structures");
  await filter.selectOption("title");
  await expect(oldCode).toContainText("Equivalence unconfirmed");
  await expect(panel.locator("summary")).toHaveCount(2);
  await filter.selectOption("prefix");
  const language = panel
    .locator("summary")
    .filter({ hasText: "HEBR 1002 and CHIN 1002" });
  await expect(language).toContainText(/Hebrew.*Chinese.*Shared number only/);
  await to.selectOption("2019-2020");
  await expect(
    panel.locator("summary").filter({ hasText: "CHNS 1002 and CHIN 1002" }),
  ).toContainText("Credit counts once");
  await expect(filter).toHaveValue("");
  await expect(page.getByLabel("Catalog on record")).toHaveValue("2026-2027");
});
