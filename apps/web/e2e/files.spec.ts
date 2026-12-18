import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import degree from "../../../fixtures/degree.json" with { type: "json" };
import current from "../../../fixtures/current.json" with { type: "json" };

async function demo(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Try a 93-credit record" }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
}

async function download(page: Page, button: RegExp) {
  const file = page.waitForEvent("download");
  await page.getByRole("button", { name: button }).click();
  const saved = await file;
  return {
    name: saved.suggestedFilename(),
    text: await readFile(await saved.path(), "utf8"),
  };
}

test("no automatic storage, reversible private load, confirm overwrite, exports and clear", async ({
  page,
}) => {
  await demo(page);
  await expect.poll(() => page.evaluate(() => localStorage.length)).toBe(0);
  await page.getByLabel("Move CS 3305").click();
  await page.getByRole("button", { name: "Summer 2027", exact: true }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Spring 2028");
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const json = await download(page, /Download private JSON/);
  const data = JSON.parse(json.text);
  expect(data.result.finish).toBe("Spring 2028");
  expect(data.result.assignments.length).toBe(9);
  expect(data.baseline.result.finish).toBe("Fall 2027");
  expect(data.inputs.snapshot.sections[0].crn).toBe("SYN-01");
  expect(data.result.validated).toBe(true);
  const save = page.getByRole("button", { name: "Save in this browser" });
  await save.click();
  await expect(page.getByText(/Saved on this browser/)).toBeVisible();
  page.once("dialog", (d) => d.dismiss());
  await save.click();
  await page.reload();
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByRole("button", { name: "Open browser copy" }).click();
  const load = page.getByRole("button", { name: "Check and open plan" });
  page.once("dialog", (d) => d.dismiss());
  await load.click();
  await expect(page.getByText("Current session unchanged.")).toBeVisible();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: json.name,
    mimeType: "application/json",
    buffer: Buffer.from(json.text),
  });
  page.once("dialog", (d) => d.accept());
  await load.click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Spring 2028", {
    timeout: 10000,
  });
  await page.getByRole("button", { name: "Restore original" }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const csv = await download(page, /Download CSV/);
  expect(csv.text).toContain("CS 3305");
  expect(csv.text).toContain("SYN-01");
  expect(csv.text).not.toMatch(/grade|approval|GPA|Marietta job/i);
  const ics = await download(page, /Download calendar/);
  expect(ics.text).toContain("BEGIN:VCALENDAR");
  expect(ics.text).toContain("CS 3305");
  expect(ics.text).not.toContain("Marietta job");
  await page.emulateMedia({ media: "print" });
  await expect(page.getByText(/GradGraph · Advising summary/)).toBeVisible();
  await expect(save).not.toBeVisible();
  await expect(page.locator(".advising-sheet")).not.toContainText(
    /Projected grade|GPA|Marietta job/,
  );
  await page.emulateMedia({ media: "screen" });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Clear plan data" }).click();
  await expect(page.getByRole("button", { name: "New plan" })).toBeVisible();
  expect(await page.evaluate(() => localStorage.length)).toBe(0);
});

test("below-threshold grade previews and rechecks a course before projecting a date", async ({
  page,
}) => {
  await demo(page);
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "All A", exact: true }),
  ).toBeVisible();
  await page.getByLabel("CS 3305 override").selectOption("F");
  await expect(page.getByText(/Preview · unapplied/)).toBeVisible();
  await page.getByRole("button", { name: "Apply grades and recheck" }).click();
  await expect(page.getByText(/A grade may block the plan/)).toBeVisible({
    timeout: 10000,
  });
  await page.getByLabel("CS 3305 override").selectOption("");
  await page.getByRole("button", { name: "Apply grades and recheck" }).click();
  await expect(page.getByText(/Review changes in Plan/)).toBeVisible({
    timeout: 10000,
  });
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
});

test("a future degree substitution leaves an empty term and an advising question", async ({
  page,
}) => {
  const attempts = current.attempts.map((row) =>
    row.course === "CS 4850"
      ? {
          ...row,
          course: "CS 3999",
          credit_confirmed: true,
          evidence: "Synthetic transcript approval",
        }
      : row,
  );
  const approvals = [
    {
      kind: "degree",
      courses: ["CS 3999"],
      substitutes_for: ["CS 4850"],
      status: "documented",
      start: "Summer 2031",
      evidence: "Private approval detail",
    },
  ];
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      kind: "degree",
      record: { ...current, attempts, approvals },
      settings: {
        start: "Fall 2030",
        terms: 4,
        summer: false,
        excluded: ["CS 4850"],
      },
    },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "decision.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(file)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByText("117 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  const summary = page.locator(".plan-summary");
  await expect(summary.locator("h2")).toHaveText("Summer 2031");
  await expect(summary).toContainText("No new classes");
  await expect(summary).toContainText("Confirm its effective date");
  await expect(page.getByText("All course slots covered")).toHaveCount(0);
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const sheet = page.locator(".advising-sheet");
  await expect(sheet).toContainText(
    "apply in Summer 2031 without enrolling in another class?",
  );
  await expect(sheet).not.toContainText("Private approval detail");
  const json = await download(page, /Download private JSON/);
  const copy = JSON.parse(json.text);
  expect(copy.result.finish).toBe("Summer 2031");
  expect(copy.result.assignments).toEqual([]);
  expect(copy.inputs.record.approvals[0].start).toBe("Summer 2031");
});

test("a failed current attempt and its retake stay separate in GPA and exports", async ({
  page,
}) => {
  const attempts = current.attempts.map((row) =>
    row.course === "CS 4850"
      ? { ...row, term: "Fall 2030", status: "in_progress", grade: "F" }
      : row,
  );
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      kind: "degree",
      record: { ...current, attempts },
      settings: { start: "Fall 2030", terms: 3 },
    },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "synthetic.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(file)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByText("117 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Spring 2031");
  await expect(
    page.getByRole("button", { name: /Details for CS 4850/ }),
  ).toHaveCount(2);
  await expect(page.getByLabel("Move CS 4850", { exact: true })).toHaveCount(1);
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  await expect(page.locator(".gpa-overrides")).toContainText(
    "Fall 2030 · F, Spring 2031 · B",
  );
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const csv = await download(page, /Download CSV/);
  expect(csv.text.match(/CS 4850/g)?.length).toBeGreaterThanOrEqual(2);
  await expect(page.locator(".advising-sheet")).toContainText("Spring 2031");
});

test("a GPA target uses whole grades and the selected catalog's progression rule", async ({
  page,
}) => {
  const plan = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      kind: "degree",
      settings: { start: "Spring 2027" },
      record: {
        year: "2025-2026",
        branch: "general",
        as_of: "Fall 2026",
        attempts: [
          {
            id: "previous",
            course: "ENGL 1101",
            credits: 3,
            grade: "B",
            term: "Fall 2026",
          },
          {
            id: "next",
            course: "CSE 1322",
            credits: 3,
            grade: "C",
            term: "Spring 2027",
            status: "planned",
          },
        ],
      },
    },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "coursework.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(plan)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  await page.getByLabel("Target GPA", { exact: true }).fill("3.10");
  await expect(
    page.getByText(/12 of 12 quality points across 3 graded credits/),
  ).toHaveCount(2);
  await expect(
    page.getByText(/CSE 1322 has a published B minimum/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await page.getByLabel("Catalog on record").selectOption("2026-2027");
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  await page.getByLabel("Target GPA", { exact: true }).fill("3.10");
  await expect(
    page.getByText(/CSE 1322 has a published B minimum/),
  ).toHaveCount(0);
  await expect(
    page.getByText(/12 of 12 quality points across 3 graded credits/),
  ).toHaveCount(2);
});

test("a projected lab failure preserves co-enrollment but leaves a one-credit retake", async ({
  page,
}) => {
  const attempts = current.attempts.map((row) =>
    ["CSE 1321", "CSE 1321L"].includes(row.course)
      ? {
          ...row,
          term: "Fall 2030",
          status: "in_progress",
          grade: row.course.endsWith("L") ? "F" : "B",
        }
      : row,
  );
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      kind: "degree",
      record: { ...current, attempts },
      settings: { start: "Fall 2030", terms: 3 },
    },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "synthetic.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(file)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByText("116 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Spring 2031");
  await expect(
    page.getByRole("button", { name: /^Details for CSE 1321L / }),
  ).toHaveCount(2);
  await page.getByRole("button", { name: /^Details for CSE 1321 / }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText(
    "CSE 1321L · Fall 2030 · F · Projected · Same-term enrollment",
  );
  await expect(
    dialog.getByRole("link", { name: /Registration .*2.8/ }),
  ).toHaveAttribute("href", /navoid=9270$/);
  await page.keyboard.press("Escape");
  await page
    .getByRole("button", { name: /^Details for CSE 1321L / })
    .last()
    .click();
  await expect(dialog).toContainText(
    "CSE 1321 · Fall 2030 · B · Projected · Prior or same term · C minimum",
  );
});

test("an external transfer has no KSU section, incoming graph or private detail in the export", async ({
  page,
}) => {
  const term = "Fall 2030";
  const attempts = current.attempts.map((a) =>
    a.course === "CS 4850"
      ? {
          ...a,
          origin: "transfer",
          status: "planned",
          accepted: true,
          term,
          original_course: "Outside 4988",
          evidence: "Private ruling",
        }
      : a,
  );
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      kind: "degree",
      record: { ...current, attempts },
      settings: { start: term, terms: 2 },
      snapshot: {
        synthetic: true,
        source: "Synthetic sections",
        snapshot_date: "2026-12-17",
        sections: [
          {
            course: "CS 4850",
            term,
            crn: "NO-BOOKING",
            delivery: "asynchronous",
            status: "open",
          },
        ],
      },
    },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "synthetic-transfer.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(file)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByText("117 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(page.locator(".plan-summary")).toContainText(
    "Confirm transfer credit",
  );
  await expect(page.locator(".plan-summary")).toContainText(
    "0 / 1 terms timed",
  );
  await page
    .getByRole("button", {
      name: "Details for CS 4850 Conditional transfer credit",
    })
    .click();
  const details = page.getByRole("dialog");
  await expect(details).toContainText("transient authorization");
  await expect(details).not.toContainText("NO-BOOKING");
  await page.getByRole("button", { name: "View dependency graph" }).click();
  await expect(
    page.getByText("Confirm prerequisites with the outside institution."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Week", exact: true }).click();
  await expect(page.locator(".week-view")).toContainText(
    "Transfer · Check outside schedule",
  );
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await expect(page.locator(".advising-sheet")).toContainText(
    "Will CS 4850 transfer",
  );
  const csv = await download(page, /Download CSV/);
  expect(csv.text).toContain("Conditional transfer credit");
  expect(csv.text).not.toMatch(/Outside 4988|Private ruling|NO-BOOKING/);
});

test("a repeat with fewer hours can reach a target missed by all A", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      kind: "degree",
      settings: { start: "Spring 2027", terms: 1 },
      record: {
        year: "2026-2027",
        branch: "general",
        as_of: "Spring 2027",
        attempts: [
          {
            id: "old",
            course: "CS 4400",
            term: "Fall 2026",
            grade: "A",
            credits: 3,
          },
          {
            id: "other",
            course: "HIST 2111",
            term: "Fall 2026",
            grade: "F",
            credits: 3,
          },
          {
            id: "new",
            course: "CS 4400",
            term: "Spring 2027",
            status: "in_progress",
            grade: "B",
            credits: 1,
          },
        ],
      },
    },
  };
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "synthetic-repeat.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(file)),
  });
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  const target = page.getByLabel("Target GPA", { exact: true });
  await target.fill("1.75");
  const range = page.getByRole("region", { name: "Repeat outcomes" });
  await expect(range).toContainText("Highest institutional GPA 2.00");
  await expect(range).toContainText("The target can be met");
  await expect(page.getByText(/fewer hours/)).toBeVisible();
  await expect(page.locator(".gpa-view")).not.toContainText("unreachable");
  await target.fill("2.01");
  await expect(range).toContainText("No combination reaches this target");
  await target.clear();
  await expect(range).toContainText("Highest institutional GPA 2.00");
  await expect(range).not.toContainText("this target");
});

test("a program preference changes the lab choice, keeps earned credit and restores the broader core", async ({
  page,
}) => {
  const record = {
    ...current,
    attempts: current.attempts.filter(
      (a) => !["BIOL 1108", "BIOL 1108L"].includes(a.course),
    ),
  };
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      kind: "degree",
      record,
      settings: { start: "Fall 2030", terms: 1, cap: 4 },
    },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "lab-choice.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(file)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByText("116 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  const summary = page.locator(".plan-summary");
  await expect(summary.locator("h2")).toHaveText("Fall 2030");
  const advice = summary.locator(".core-guidance");
  await advice.locator("summary").click();
  await expect(advice).toContainText("two four-hour lab sciences");
  await expect(
    advice.getByRole("link", { name: /2026-2027 program/ }),
  ).toHaveAttribute("href", /poid=11680/);
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await expect(page.locator(".advising-sheet")).toContainText(
    "fit the BSCS recommendations?",
  );
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await page.getByText("Class preferences", { exact: true }).click();
  const toggle = page.getByLabel("Prefer BSCS math and lab choices");
  await toggle.check();
  await expect(advice).toHaveCount(0);
  await expect(
    page.getByRole("button", {
      name: /^Details for (BIOL|CHEM|PHYS) [0-9]{4}L /,
    }),
  ).toHaveCount(1);
  await expect(summary.locator("h2")).toHaveText("Fall 2030");
  await expect(summary).toContainText("4 credits left");
  await page.getByRole("button", { name: "Restore original" }).click();
  await expect(advice).toBeVisible();
  await expect(toggle).not.toBeChecked();
});

test("official registration status changes a reserved section without changing the degree or grades", async ({
  page,
}) => {
  const term = "Fall 2030";
  const course = "CS 4850";
  const base = { term, course, status: "open", delivery: "asynchronous" };
  const sections = [
    { ...base, crn: "SYN-M", campus_restriction: "main" },
    { ...base, crn: "SYN-O", campus_restriction: "online_learner" },
  ];
  const record = {
    ...current,
    attempts: current.attempts.filter((a) => a.course !== course),
  };
  const data = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      kind: "degree",
      record,
      settings: { start: term, terms: 1, strict_terms: [term] },
      snapshot: {
        source: "Synthetic test",
        synthetic: true,
        snapshot_date: "2030-01-01",
        sections,
      },
    },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "campus.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(data)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByText("117 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Week", exact: true }).click();
  const crns = page.getByLabel("CRN for CS 4850");
  await expect(crns).toHaveValue("SYN-M");
  await crns.selectOption("SYN-O");
  await expect(
    page.getByText("KSU Online Learner status is required for this section."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: /Lock SYN-O/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await page.getByText("Offerings and solver", { exact: true }).click();
  const flag = page.getByLabel("KSU lists me as an Online Learner");
  await expect(flag).not.toBeChecked();
  await flag.check();
  await expect(page.locator(".plan-summary h2")).toHaveText(term);
  await page.getByRole("button", { name: "Week", exact: true }).click();
  await expect(crns).toHaveValue("SYN-O");
  await crns.selectOption("SYN-M");
  await expect(
    page.getByText("This section excludes Online Learners."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const saved = JSON.parse(
    (await download(page, /Download private JSON/)).text,
  );
  expect(saved.inputs.settings.online_learner).toBe(true);
  expect(saved.result.assignments[0].crn).toBe("SYN-O");
  expect(saved.result.validated).toBe(true);
  expect(saved.result.weeks[0].sections[0].campus_restriction).toBe(
    "online_learner",
  );
  expect(saved.result.audit.applied).toBe(120);
});

test("grade and term evidence distinguish an older AI prerequisite from a degree substitution", async ({
  page,
}) => {
  const record = {
    ...degree.record,
    attempts: [
      ...degree.record.attempts,
      {
        id: "older-ai",
        course: "CS 3642",
        term: "Fall 2025",
        grade: "C",
        credits: 3,
      },
    ],
  };
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: { ...degree, record },
  };
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "older-ai.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(file)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await page.getByRole("button", { name: "Graph", exact: true }).click();
  await page.getByLabel("Course to inspect").selectOption("AI 4267");
  const term = page.getByLabel("Term to test");
  const check = page.getByRole("button", { name: "Check eligibility" });
  const answer = page.locator(".measured");
  await term.selectOption("Spring 2027");
  await check.click();
  await expect(answer).toContainText("Owl Express also lists CS 3642");
  await expect(answer).toContainText("separate degree decision");
  await expect(answer.locator("li")).toContainText([/AI 3642/]);
  await expect(
    answer.getByRole("link", { name: /AI 4267.*course detail/ }),
  ).toHaveAttribute("href", /catalog.kennesaw.edu/);
  await expect(
    answer.getByRole("link", { name: /Owl Express/ }),
  ).toHaveAttribute(
    "href",
    /cat_term_in=202701&crse_numb_in=4267&subj_code_in=AI$/,
  );
  await term.selectOption("Fall 2027");
  await expect(answer).toHaveCount(0);
  await check.click();
  await expect(answer).toContainText("CS 3642");
  await expect(answer.getByRole("link", { name: /Owl Express/ })).toHaveCount(
    0,
  );
});

test("conflicting grade fields in a plan never replace the open record", async ({
  page,
}) => {
  await demo(page);
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const clean = JSON.stringify({
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: degree,
  });
  const ambiguous = clean.replace('"grade":"B"', '"grade":"F","grade":"B"');
  expect(ambiguous).not.toBe(clean);
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "two-grades.json",
    mimeType: "application/json",
    buffer: Buffer.from(ambiguous),
  });
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.locator(".plan-files")).toContainText(
    /Current session unchanged\.\s*Duplicate JSON field/,
  );
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
});
