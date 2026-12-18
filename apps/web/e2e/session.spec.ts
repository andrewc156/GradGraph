import { test, expect, type Page } from "@playwright/test";

async function newPlan(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await expect(page.getByLabel("Catalog on record")).toHaveValue("2026-2027");
}

function deferred() {
  let resolve!: () => void;
  const promise = new Promise<void>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

async function holdRequest(page: Page, endpoint: string) {
  const started = page.waitForRequest("**/" + endpoint);
  const release = deferred();
  const sent = deferred();
  await page.route(
    "**/" + endpoint,
    async (route) => {
      await release.promise;
      try {
        await route.continue();
      } finally {
        sent.resolve();
      }
    },
    { times: 1 },
  );
  return {
    started,
    async finish() {
      release.resolve();
      await sent.promise;
      const request = await started;
      const response = await request.response();
      if (response) await response.finished();
      await page.evaluate(
        () =>
          new Promise<void>((resolve) =>
            requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
          ),
      );
    },
  };
}

test("a pending example cannot replace a newer catalog selection", async ({
  page,
}) => {
  await newPlan(page);
  const delayed = await holdRequest(page, "sections/import");
  await page.getByRole("button", { name: "Try a 93-credit record" }).click();
  await delayed.started;
  const catalog = page.getByLabel("Catalog on record");
  await catalog.selectOption("2025-2026");
  await delayed.finish();
  await expect(catalog).toHaveValue("2025-2026");
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Try a 93-credit record" }),
  ).toBeEnabled();
});

test("returning to a course after changing the graph selection allows a new test", async ({
  page,
}) => {
  await newPlan(page);
  await page.getByRole("button", { name: "Try a 93-credit record" }).click();
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  await page.getByRole("button", { name: "View dependency graph" }).click();
  const delayed = await holdRequest(page, "explain");
  const testDelay = page.getByRole("button", { name: "Test a delay" });
  await testDelay.click();
  await delayed.started;
  const target = page.getByLabel("Course to inspect");
  await target.selectOption("ENGL 1101");
  await expect(
    page.getByRole("button", { name: "Check eligibility" }),
  ).toBeVisible();
  await target.selectOption("CS 3305");
  await delayed.finish();
  await expect(
    page.getByText("Solving the original and tested scenarios…"),
  ).not.toBeVisible();
  await expect(page.locator(".measured")).not.toBeVisible();
  await testDelay.click();
  await expect(page.locator(".measured")).toContainText("+1 calendar term");
});

for (const button of ["Try a 93-credit record", "Load 120-credit example"]) {
  test(
    button + " starts with its own timeline, without private exceptions",
    async ({ page }) => {
      await newPlan(page);
      await page.getByRole("button", { name: "Compare", exact: true }).click();
      await page.getByRole("checkbox", { name: "2016-2017" }).check();
      await page.getByLabel("My enrollment history is complete").check();
      await page.getByText("Major changes, readmission and exceptions").click();
      await page
        .getByLabel("Exception evidence")
        .fill("Private test exception");
      await page.getByRole("button", { name: "Record", exact: true }).click();
      page.once("dialog", (dialog) => dialog.accept());
      await page.getByRole("button", { name: button }).click();
      if (button.includes("93"))
        await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
      else await expect(page.getByText("120 / 120 applied")).toBeVisible();
      await page.getByRole("button", { name: "Compare", exact: true }).click();
      await expect(
        page.getByRole("checkbox", { name: "2016-2017" }),
      ).not.toBeChecked();
      await expect(
        page.getByLabel("My enrollment history is complete"),
      ).not.toBeChecked();
      await page.getByRole("button", { name: "Export", exact: true }).click();
      await page.getByRole("button", { name: "Save in this browser" }).click();
      const saved = await page.evaluate(() =>
        JSON.parse(localStorage.getItem("gradgraph.plan.v1")!),
      );
      expect(saved.timeline.attended).toEqual([]);
      expect(saved.timeline.exceptions).toEqual({});
    },
  );
}

test("a synthetic transcript stays labeled without a demo schedule and after saving", async ({
  page,
}) => {
  await newPlan(page);
  await page.getByRole("button", { name: "Load 120-credit example" }).click();
  await expect(page.getByText("120 / 120 applied")).toBeVisible();
  await expect(
    page.getByText(/Synthetic record for demonstration\. Start a new plan/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await expect(page.locator(".advising-sheet")).toContainText(
    "Synthetic record",
  );
  await page.getByRole("button", { name: "Save in this browser" }).click();
  await page.reload();
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByRole("button", { name: "Open browser copy" }).click();
  await expect(page.getByText(/Synthetic record/)).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(
    page.getByText(/Synthetic record for demonstration\. Start a new plan/),
  ).toBeVisible();
});

test("a slow private file cannot displace a later file selection", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.evaluate(() => {
    const read = File.prototype.text;
    File.prototype.text = async function (this: File) {
      const value = await read.call(this);
      if (this.name === "first.json") {
        document.title = "First read pending";
        await new Promise<void>((resolve) =>
          window.addEventListener("finish-first", () => resolve(), {
            once: true,
          }),
        );
        document.title = "First read finished";
      }
      return value;
    };
  });
  const input = page.getByLabel("Import plan JSON");
  const choose = (name: string, year: string) =>
    input.setInputFiles({
      name,
      mimeType: "application/json",
      buffer: Buffer.from(
        JSON.stringify({
          format: "gradgraph.plan",
          revision: 1,
          timeline: {},
          inputs: {
            kind: "degree",
            settings: {},
            record: {
              year,
              branch: "general",
              as_of: "Spring 2027",
              attempts: [],
            },
          },
        }),
      ),
    });
  await choose("first.json", "2016-2017");
  await expect(page).toHaveTitle("First read pending");
  await choose("second.json", "2025-2026");
  const selection = page
    .getByRole("region", { name: "Private plan files" })
    .locator(".notice");
  await expect(selection).toContainText("2025-2026");
  await page.evaluate(() => window.dispatchEvent(new Event("finish-first")));
  await expect(page).toHaveTitle("First read finished");
  await page.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      ),
  );
  await expect(selection).toContainText("2025-2026");
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByLabel("Catalog on record")).toHaveValue("2025-2026");
});

test("clearing a session with blocked storage warns about any browser copy", async ({
  page,
}) => {
  await newPlan(page);
  await page.getByRole("button", { name: "Load 120-credit example" }).click();
  await expect(page.getByText("120 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await page.getByRole("button", { name: "Save in this browser" }).click();
  await expect(page.getByText(/Saved on this browser/)).toBeVisible();
  await page.evaluate(() => {
    Storage.prototype.removeItem = () => {
      throw new DOMException("blocked", "SecurityError");
    };
  });
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Clear plan data" }).click();
  await expect(page.getByRole("button", { name: "New plan" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("browser copy");
  await expect(page.getByRole("alert")).toContainText("site data");
  expect(
    await page.evaluate(
      () => localStorage.getItem("gradgraph.plan.v1") !== null,
    ),
  ).toBe(true);
});

test("the local app can read its API but cannot send a request to another origin", async ({
  page,
}) => {
  let reachedOtherOrigin = false;
  const outside = "https://gradgraph.invalid/test";
  await page.route(outside, (route) => {
    reachedOtherOrigin = true;
    return route.fulfill({
      status: 200,
      headers: { "Access-Control-Allow-Origin": "*" },
      body: "Unexpected request",
    });
  });
  await newPlan(page);
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  const blocked = await page.evaluate(async (url) => {
    try {
      await fetch(url);
      return false;
    } catch {
      return true;
    }
  }, outside);
  expect(blocked).toBe(true);
  expect(reachedOtherOrigin).toBe(false);
});
