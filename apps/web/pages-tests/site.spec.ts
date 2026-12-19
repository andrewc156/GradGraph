import { test as base, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { execFileSync } from "node:child_process";

const test = base.extend<{ site: Page }>({
  site: async ({ page, baseURL }, use) => {
    const problems: string[] = [];
    const root = new URL(baseURL!);
    page.on("pageerror", (error) => problems.push(error.message));
    page.context().on("request", (request) => {
      const url = new URL(request.url());
      if (url.protocol === "blob:" || url.protocol === "data:") return;
      if (
        request.method() !== "GET" ||
        url.origin !== root.origin ||
        !url.pathname.startsWith(root.pathname) ||
        url.search ||
        request.postData()
      )
        problems.push(request.method() + " " + url.pathname);
    });
    page.context().on("response", (response) => {
      if (response.status() >= 400)
        problems.push(
          response.status() + " " + new URL(response.url()).pathname,
        );
    });
    await page.goto("./");
    await expect(page.locator(".path-finish")).toContainText("Fall 2027");
    await expect
      .poll(() =>
        page
          .locator(".brand img")
          .evaluate((image: HTMLImageElement) => image.naturalWidth),
      )
      .toBeGreaterThan(0);
    await use(page);
    expect(problems).toEqual([]);
  },
});

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

async function example(page: Page) {
  await button(page, "New plan").click();
  await button(page, "Try a 93-credit record").click();
  const finish = page.locator(".plan-summary h2");
  await expect(finish).toHaveText("Fall 2027");
  await expect(page.getByText("27 credits left")).toBeVisible();
  return finish;
}

test("sample loads without the runtime, then solves a new constraint and repairs a conflict", async ({
  site: page,
}) => {
  const finish = page.getByTestId("finish");
  await button(page, "Try a sample student").click();
  await expect(finish).toHaveText("Fall 2027");
  await button(page, "Move CS 3305 to summer").click();
  await expect(finish).toHaveText("Spring 2028");
  await expect(page.locator("article.moved")).toHaveCount(4);
  expect(page.workers()).toHaveLength(0);
  await button(page, "Restore original").click();
  await page.getByLabel("Require starts").check();
  await expect(finish).toHaveText("Spring 2028");
  expect(page.workers()).toHaveLength(1);
  await page.getByLabel("Finish by").selectOption({ label: "Fall 2027" });
  await expect(finish).toHaveText("No feasible plan");
  await button(page, "Allow early starts").click();
  await expect(finish).toHaveText("Fall 2027");
});

test("first-year search proves a 120-credit plan on a cold start", async ({
  site: page,
}) => {
  await button(page, "New plan").click();
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await button(page, "Plan").click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Summer 2029");
  await button(page, "Export").click();
  const download = page.waitForEvent("download");
  await button(page, "Download private JSON").click();
  const file = await download;
  const result = JSON.parse(await readFile(await file.path(), "utf8")).result;
  expect(result).toMatchObject({
    status: "optimal",
    validated: true,
    finish: "Summer 2029",
    audit: { applied: 120 },
  });
});

test("projects all eleven catalogs, checks the weekly calendar, GPA and delay chain", async ({
  site: page,
}) => {
  await example(page);
  await button(page, "Week").click();
  await page.getByLabel("Week of").selectOption("2027-03-08");
  await expect(
    page.getByText("No meetings or shifts this week."),
  ).toBeVisible();
  await button(page, "Plan").click();
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  await button(page, "View dependency graph").click();
  await button(page, "Test a delay").click();
  await expect(page.locator(".measured")).toContainText("+1 calendar term");
  await button(page, "GPA").click();
  await expect(
    page.getByRole("heading", { name: "All A", exact: true }),
  ).toBeVisible();
  await button(page, "Compare").click();
  const rows = page
    .getByRole("region", { name: "Catalog results" })
    .locator("tbody tr");
  await expect(rows).toHaveCount(11);
  await button(page, "Compare projected finishes").click();
  await expect(page.locator("tr.on-record")).toContainText("Fall 2027");
  await expect(rows.filter({ hasText: "optimal" })).toHaveCount(6);
  await expect(rows.filter({ hasText: "Spring 2028" })).toHaveCount(1);
  expect(
    await rows
      .locator("td:nth-child(3)")
      .evaluateAll((cells) =>
        cells.map((c) => Number(c.firstChild?.textContent)),
      ),
  ).toEqual([93, 93, 93, 93, 93, 90, 87, 81, 81, 67, 67]);
});

test("rechecks a moved plan after reload and clears browser data on request", async ({
  site: page,
}) => {
  const finish = await example(page);
  await page.getByLabel("Move CS 3305", { exact: true }).click();
  await button(page, "Summer 2027").click();
  await expect(finish).toHaveText("Spring 2028");
  await button(page, "Export").click();
  expect(await page.evaluate(() => localStorage.length)).toBe(0);
  await button(page, "Save in this browser").click();
  await expect(page.getByText(/Saved on this browser/)).toBeVisible();
  await page.reload();
  await button(page, "Open plan").click();
  await button(page, "Open browser copy").click();
  page.once("dialog", (d) => d.accept());
  await button(page, "Check and open plan").click();
  await expect(finish).toHaveText("Spring 2028");
  await button(page, "Restore original").click();
  await expect(finish).toHaveText("Fall 2027");
  await button(page, "Export").click();
  page.once("dialog", (d) => d.accept());
  await button(page, "Clear plan data").click();
  await expect(button(page, "New plan")).toBeVisible();
  expect(await page.evaluate(() => localStorage.length)).toBe(0);
  await expect.poll(() => page.workers().length).toBe(0);
});

type Witness = {
  year: string;
  branch: string;
  attempts: { course: string; grade: string }[];
};

test("all 32 independent transcripts, missing projects and grade floors survive browser import", async ({
  site: page,
}) => {
  test.setTimeout(360_000);
  const records: [Witness, string][] = JSON.parse(
    execFileSync(
      "uv",
      [
        "run",
        "--frozen",
        "python",
        "-c",
        `
import json
from fixtures.transcripts import CASES, PATHS, passing_record
print(json.dumps([
    [passing_record(year, path).model_dump(mode="json"), criteria[-1]]
    for year, criteria in CASES.items()
    for path in (["general"] if year < "2020" else ["general", *PATHS])
]))
`,
      ],
      { cwd: "../..", encoding: "utf8" },
    ),
  );
  expect(records).toHaveLength(32);
  await button(page, "Open plan").click();
  async function check(record: Witness, hours: number) {
    const data = {
      format: "gradgraph.plan",
      revision: 1,
      timeline: {},
      inputs: {
        kind: "degree",
        record: { ...record, synthetic: true },
        settings: { start: "Fall 2030", terms: 1 },
      },
    };
    await page.getByLabel("Import plan JSON").setInputFiles({
      name: "synthetic.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(data)),
    });
    page.once("dialog", (dialog) => dialog.accept());
    await button(page, "Check and open plan").click();
    await expect(page.getByLabel("Catalog on record")).toHaveValue(record.year);
    await expect(page.locator(".mini-audit b")).toHaveText(
      hours + " / 120 applied",
    );
    await button(page, "Export").click();
  }
  for (const [record, floor] of records) {
    await test.step(record.year + " " + record.branch, async () => {
      await check(record, 120);
      if (record.branch !== "general") return;
      const missing = structuredClone(record);
      missing.attempts.find((row) => row.course === "CS 4850")!.course =
        "HIST 2112";
      await check(missing, 117);
      const intro = record.year < "2018" ? "CS 1302" : "CSE 1322L";
      record.attempts.find((row) => row.course === intro)!.grade =
        floor === "B" ? "C" : "D";
      await check(record, record.year < "2018" ? 116 : 119);
    });
  }
});

test("plan verification blocks tab switches until confirmation or cancellation", async ({
  site: page,
}) => {
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/worker.js", async (route) => {
    await held;
    await route.continue();
  });
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: { attended: ["2017-2018"] },
    inputs: {
      kind: "degree",
      record: {
        year: "2017-2018",
        branch: "general",
        as_of: "Spring 2027",
        synthetic: true,
        attempts: [],
      },
      settings: { start: "Spring 2027", terms: 1 },
    },
  };
  await button(page, "Open plan").click();
  const select = () =>
    page.getByLabel("Import plan JSON").setInputFiles({
      name: "history.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(file)),
    });
  const check = button(page, "Check and open plan");
  const compare = button(page, "Compare");
  try {
    await select();
    await check.click();
    await expect(
      page.getByText(/Checking the record, source revisions/),
    ).toBeVisible();
    await expect(compare).toBeDisabled({ timeout: 3000 });
    await expect(button(page, "GPA")).toBeDisabled();
    await expect(button(page, "Graph")).toBeDisabled();
    await button(page, "Cancel import").click();
    await expect(compare).toBeEnabled();
    await select();
    page.once("dialog", (d) => d.accept());
    await check.click();
    await expect(compare).toBeDisabled();
  } finally {
    release();
  }
  await compare.click();
  await expect(
    page.getByRole("checkbox", { name: "2017-2018", exact: true }),
  ).toBeChecked();
  await expect(page.locator("tr.on-record")).toContainText("2017-2018");
});
