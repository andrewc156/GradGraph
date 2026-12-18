import { writeFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";

const target = process.env.GRADGRAPH_TIMINGS;
const scenarios = {
  sample: ["Try a sample student", '[data-testid="finish"]', "Fall 2027"],
  first_year: ["Plan", ".plan-summary h2", "Summer 2029"],
  comparison: ["Compare projected finishes", "tr.on-record", "Fall 2027"],
};
type Workload = keyof typeof scenarios;

async function measure(page: Page, name: Workload) {
  const [action, selector, finish] = scenarios[name];
  const button = (label: string) =>
    page.getByRole("button", { name: label, exact: true });
  await page.goto("/");
  await expect(page.locator(".path-finish")).toContainText("Fall 2027");
  if (name !== "sample") {
    await button("New plan").click();
    await expect(page.getByText("0 / 120 applied")).toBeVisible();
  }
  if (name === "comparison") {
    await button("Try a 93-credit record").click();
    await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
    await button("Compare").click();
    await expect(page.locator("tr.on-record")).toContainText("27 cr left");
  }
  const route = name === "comparison" ? "/compare" : "/plans";
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === route,
  );
  await button(action).evaluate(
    (el, { selector, finish }) => {
      el.addEventListener(
        "click",
        () => {
          performance.mark("start");
          function check() {
            const node = document.querySelector<HTMLElement>(selector);
            if (node?.offsetHeight && node.innerText.includes(finish)) {
              performance.measure("finish", "start");
            } else {
              requestAnimationFrame(check);
            }
          }
          requestAnimationFrame(check);
        },
        { once: true },
      );
    },
    { selector, finish },
  );
  await button(action).click();
  const received = await response;
  expect(received.status()).toBe(200);
  const body = await received.json();
  if (name === "comparison") {
    expect(body.rows).toHaveLength(11);
    expect(
      body.rows.filter((row: { validated: boolean }) => row.validated),
    ).toHaveLength(6);
    await expect(page.locator("tr.on-record")).toContainText(
      "2 conditional terms",
    );
  } else {
    expect(body).toMatchObject({ status: "optimal", validated: true });
    if (name === "first_year") expect(body.audit.applied).toEqual(120);
  }
  const value = await page.waitForFunction(
    () => performance.getEntriesByName("finish", "measure")[0]?.duration,
  );
  return Math.round((await value.jsonValue()) * 10) / 10;
}

if (target) {
  test("warm click to the first rendered result", async ({ browser, page }) => {
    test.setTimeout(240000);
    const times: Record<Workload, number[]> = {
      sample: [],
      first_year: [],
      comparison: [],
    };
    for (let round = 0; round <= 5; round++) {
      for (const name of Object.keys(times) as Workload[]) {
        const duration = await measure(page, name);
        if (round) times[name].push(duration);
      }
    }
    writeFileSync(
      target,
      JSON.stringify(
        { chromium: browser.version(), warmups: 1, click_to_frame_ms: times },
        null,
        2,
      ) + "\n",
    );
  });
}
