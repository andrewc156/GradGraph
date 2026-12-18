import { AxeBuilder } from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });

async function checkScreen(page: Page, screen: string) {
  await page.evaluate(() => document.fonts.ready);
  if (process.env.GRADGRAPH_QA) {
    await page.screenshot({
      path: test.info().outputPath(screen + ".png"),
      animations: "disabled",
    });
  }
  const width = await page.evaluate(
    () => document.documentElement.scrollWidth - innerWidth,
  );
  expect
    .soft(width, screen + " horizontal overflow in pixels")
    .toBeLessThanOrEqual(1);
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  const issues = violations.map((v) => [
    v.id,
    v.nodes.length,
    v.nodes[0].target,
    v.nodes[0].failureSummary,
  ]);
  expect.soft(issues, screen).toEqual([]);
}

test("home, sample, and failed deadline are accessible without external requests", async ({
  page,
}) => {
  const external: string[] = [];
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.hostname !== "127.0.0.1") {
      external.push(url.hostname);
      return route.abort();
    }
    return route.continue();
  });
  await page.goto("/");
  await expect(page.locator(".path-finish")).toContainText("Fall 2027");
  await checkScreen(page, "Home");
  await button(page, "Try a sample student").click();
  const finish = page.getByTestId("finish");
  await expect(finish).toHaveText("Fall 2027");
  await checkScreen(page, "Sample");
  await page.getByLabel("Require starts").check();
  await page.getByLabel("Finish by").selectOption({ label: "Fall 2027" });
  await expect(finish).toHaveText("No feasible plan");
  await checkScreen(page, "Impossible deadline");
  expect(external).toEqual([]);
});

test("student screens reflow and expose names, roles and states", async ({
  page,
}) => {
  test.setTimeout(90000);
  await page.goto("/");
  await button(page, "New plan").click();
  await expect(button(page, "Try a 93-credit record")).toBeVisible();
  await checkScreen(page, "New record");
  await button(page, "Try a 93-credit record").click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027", {
    timeout: 15000,
  });
  await checkScreen(page, "Plan");
  await button(page, "Details for CS 3305 Data Structures").click();
  await expect(page.getByRole("dialog")).toContainText("Data Structures");
  await checkScreen(page, "Course details");
  await page.keyboard.press("Escape");
  await button(page, "Graph").click();
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
  await checkScreen(page, "Graph");
  await page.locator(".dependency-map").scrollIntoViewIfNeeded();
  const map = page.locator(".dependency-map");
  await expect
    .poll(() =>
      map.evaluate((element) => {
        const bounds = element.getBoundingClientRect();
        return Array.from(element.querySelectorAll(".dependency-card"))
          .filter((node) => {
            const { top, left, right, bottom } = node.getBoundingClientRect();
            return (
              top < bounds.top ||
              left < bounds.left ||
              right > bounds.right ||
              bottom > bounds.bottom
            );
          })
          .map((n) => n.textContent);
      }),
    )
    .toEqual([]);
  await checkScreen(page, "Course links");
  const evidence = page.getByRole("link", {
    name: "Registration evidence",
    exact: true,
  });
  await evidence.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#registration-evidence")).toBeFocused();
  await expect(page.locator("#registration-evidence h3")).toContainText(
    "CS 3305",
  );
  await page.getByRole("link", { name: "Back to dependencies" }).click();
  await expect(page.locator("#graph-tools")).toBeFocused();
  await button(page, "Text view").click();
  await expect(page.locator(".dependency-list")).toContainText("CS 3305");
  await page.setViewportSize({ width: 375, height: 812 });
  await checkScreen(page, "Graph list on phone");
  for (const [tab, selector] of [
    ["Week", ".week-view"],
    ["Record", ".mini-audit"],
    ["Audit", ".requirement"],
    ["GPA", ".gpa-view"],
    ["Compare", ".attendance"],
    ["Export", ".advising-sheet"],
  ]) {
    await button(page, tab).click();
    await expect(page.locator(selector).first()).toBeVisible();
    if (tab === "Week") {
      await expect(page.getByLabel("Week of")).toBeInViewport();
    }
    if (tab === "Compare" || tab === "Audit") {
      await expect(page.locator(selector).first()).toBeInViewport();
    }
    await checkScreen(page, tab + " on phone");
    if (tab === "Compare") {
      const details = page.getByRole("button", { name: /degree details ·/ });
      await expect(details).toHaveAttribute("aria-expanded", "false");
      await details.focus();
      await page.keyboard.press("Enter");
      await expect(details).toHaveAttribute("aria-expanded", "true");
      const catalog = page.getByLabel("Catalog on record");
      await expect(catalog).toHaveValue("2026-2027");
      const path = page.getByRole("combobox", { name: "Pathway", exact: true });
      await path.selectOption("cyber");
      await details.click();
      await expect(catalog).not.toBeVisible();
      await expect(page.locator(".attendance")).toBeInViewport();
      await details.click();
      await expect(path).toHaveValue("cyber");
      await path.selectOption("general");
      await details.click();
    }
    if (tab === "Audit") {
      const summary = page.getByText(
        "Check 2026-2027 course hours and programming grades",
        {
          exact: true,
        },
      );
      await summary.click();
      await page.getByLabel("Degree or core course").selectOption("CS 3305");
      await summary.evaluate((element) =>
        element.scrollIntoView({ block: "start" }),
      );
      await checkScreen(page, "Course sources on phone");
    }
  }
});

test("narrow screens show one term and keep the comparison within reach", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto("/");
  await page.getByRole("button", { name: /Move CS 3305 to summer/ }).click();
  await expect(page.getByTestId("finish")).toHaveText("Spring 2028");
  await expect(page.locator(".term:visible")).toHaveCount(1);
  await expect(page.locator(".term:visible")).toContainText("Summer 2027");
  await checkScreen(page, "Moved sample on phone");
  await page.goto("/");
  await button(page, "New plan").click();
  await button(page, "Try a 93-credit record").click();
  const finish = page.locator(".plan-summary h2");
  await expect(finish).toHaveText("Fall 2027", { timeout: 15000 });
  await expect(page.locator(".term:visible")).toHaveCount(1);
  await page.getByLabel("Move CS 3305", { exact: true }).click();
  await button(page, "Summer 2027").click();
  await expect(finish).toHaveText("Spring 2028", { timeout: 15000 });
  const changeList = page.locator(".delta-list");
  const toggle = changeList.locator("summary");
  await expect(toggle).toContainText("Fall 2027 → Spring 2028");
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(changeList).toContainText("CS 3305");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Term to display")).toHaveValue("Summer 2027");
  await page.getByLabel("Term to display").selectOption("Spring 2028");
  await expect(page.locator(".term:visible")).toContainText("CS 4850");
  await expect(page.locator(".term:visible h3")).toBeInViewport();
  const original = page.getByRole("button", { name: /Original Fall 2027/ });
  await expect(original).toBeInViewport();
  const term = page.locator(".term:visible");
  const chooser = page.locator(".board .mobile-term");
  const compare = page.locator(".degree-switch");
  const box = async (target: typeof term) =>
    target.evaluate((element) => {
      const { top, bottom } = element.getBoundingClientRect();
      return { top, bottom };
    });
  expect((await box(chooser)).top).toBeGreaterThanOrEqual(
    (await box(compare)).bottom - 1,
  );
  expect((await box(term)).top).toBeGreaterThanOrEqual(
    (await box(chooser)).bottom,
  );
  await page.evaluate(() => window.scrollBy(0, 180));
  await expect(original).toBeInViewport();
  await expect(chooser).toBeInViewport();
  await page.getByLabel("Term to display").selectOption("Fall 2027");
  await expect(term.locator("h3")).toHaveText("Fall 2027");
  await expect(term.locator("h3")).toBeInViewport();
  expect((await box(term)).top).toBeGreaterThanOrEqual(
    (await box(chooser)).bottom,
  );
  await checkScreen(page, "Pinned course on phone");
  await original.click();
  await expect(finish).toHaveText("Fall 2027");
  await toggle.click();
  await expect(changeList).toContainText("CS 4850");
  await expect(toggle).toContainText("Fall 2027 → Spring 2028");
  await toggle.click();
  await button(page, "Graph").click();
  await expect(page.locator(".dependency-list")).toBeVisible();
});
