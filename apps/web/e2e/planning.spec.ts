import { expect, test, type Page } from "@playwright/test";
import { tabThroughControls } from "./keyboard";
import path from "node:path";
import degree from "../../../fixtures/degree.json" with { type: "json" };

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
  browserName,
}) => {
  const finish = await open(page);
  await expect(page.getByText("27 credits left")).toBeVisible();
  await expect(page.getByText("1 / 3 terms timed")).toBeVisible();
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  const detail = page.getByRole("dialog");
  await expect(detail).toContainText("MATH 2345");
  await expect(detail).toContainText("CPE 3000");
  await expect(detail).toContainText("SYN-01");
  await expect(
    detail.getByRole("link", { name: /Owl Express · CS 3305 · Spring 2027/ }),
  ).toHaveAttribute(
    "href",
    /cat_term_in=202701&crse_numb_in=3305&subj_code_in=CS$/,
  );
  await expect(detail).toContainText("6 graded course routes");
  await page.keyboard.press("Escape");
  const move = page.getByLabel("Move CS 3305", { exact: true });
  await move.focus();
  await page.keyboard.press("Enter");
  await tabThroughControls(page, browserName);
  await expect(
    page.getByRole("button", { name: "Summer 2027", exact: true }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(finish).toHaveText("Spring 2028");
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  await expect(
    detail.getByRole("link", { name: /Owl Express · CS 3305 · Summer 2027/ }),
  ).toHaveAttribute("href", /cat_term_in=202705&crse_numb_in=3305/);
  await expect(detail).not.toContainText("CS 3305 · Spring 2027 prerequisites");
  await page.keyboard.press("Escape");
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

test("section permission is visible in Record and tied to the right CRN on a recomputed plan", async ({
  page,
}) => {
  const finish = await open(page);
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await page.getByText(/Approvals \(0\)/).click();
  await page.getByRole("button", { name: "Add approval" }).click();
  const form = page
    .locator("form.approval-fields")
    .filter({ hasText: "Approval type" });
  await form.getByLabel("Approval type").selectOption("permission");
  await form.getByLabel("Courses covered").fill("CS 3305");
  await form.getByLabel("Status").selectOption("documented");
  await form.getByLabel("Section CRN").fill("SYN-01");
  await form.getByLabel("Evidence").fill("Synthetic section clearance");
  await form.getByRole("button", { name: "Save approval" }).click();
  await expect(form.getByRole("alert")).toContainText("one course");
  await form.getByLabel("First term").fill("Spring 2027");
  await form.getByRole("button", { name: "Save approval" }).click();
  await expect(page.locator(".approvals")).toContainText("CRN SYN-01");
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  const snapshot = {
    ...degree.snapshot,
    sections: degree.snapshot.sections.map((s) => ({ ...s, permission: true })),
  };
  await page.locator(".section-import > summary").click();
  await page.getByLabel("Import sections").setInputFiles({
    name: "permissions.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(snapshot)),
  });
  await page.getByRole("button", { name: "Replace schedule" }).click();
  await expect(finish).toHaveText("Fall 2027");
  await page.getByRole("button", { name: "Details for CS 3305" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Section permission · Approval 1");
  await expect(dialog).not.toContainText("Synthetic section clearance");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await page.getByText(/Approvals \(1\)/).click();
  await page.getByRole("button", { name: /Edit .*permission 1/i }).click();
  await form.getByLabel("Section CRN").fill("SYN-02");
  await form.getByRole("button", { name: "Save changes" }).click();
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(finish).toHaveText("Spring 2028");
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

test("historical audits stay available before the registration snapshot starts", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Catalog on record").selectOption("2019-2020");
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(
    page.getByText(
      "Registration rules start in Fall 2026. Use Record for earlier coursework.",
    ),
  ).toBeVisible();
  await page.getByLabel("Horizon (terms)").selectOption("1");
  await page.getByLabel("Start year").selectOption("2026");
  await page
    .getByRole("combobox", { name: "Start term", exact: true })
    .selectOption("Summer");
  await expect(page.locator(".solve-failure")).toContainText(
    "Registration rules start in Fall 2026",
  );
  await page
    .getByRole("combobox", { name: "Start term", exact: true })
    .selectOption("Fall");
  await expect(page.locator(".solve-failure")).toContainText(
    "No feasible plan",
  );
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await expect(page.getByLabel("Catalog on record")).toHaveValue("2019-2020");
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
});

test("department GPA basis stays scoped to one course permission", async ({
  page,
}) => {
  await open(page);
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await page.getByText(/Approvals \(0\)/).click();
  await page.getByRole("button", { name: "Add approval" }).click();
  const form = page.locator("form.approval-fields");
  await form.getByLabel("Approval type").selectOption("permission");
  await form.getByLabel("Status").selectOption("documented");
  await form.getByLabel("Evidence").fill("Synthetic certificate");
  const basis = form.getByLabel("GPA confirmed by department");
  await basis.selectOption("institutional");
  await form.getByLabel("Courses covered").fill("CS 4400");
  await form.getByRole("button", { name: "Save approval" }).click();
  await expect(form.getByRole("alert")).toContainText(
    "CS 4493 or CSE 4983 alone",
  );
  await form.getByLabel("Courses covered").fill("CS 4493");
  await form.getByRole("button", { name: "Save approval" }).click();
  await expect(page.locator(".approvals")).toContainText(
    "CS 4493 · institutional GPA",
  );
  await page.getByRole("button", { name: /Edit .*permission 1/i }).click();
  await expect(basis).toHaveValue("institutional");
  await basis.selectOption("cumulative");
  await form.getByRole("button", { name: "Save changes" }).click();
  await expect(page.locator(".approvals")).toContainText(
    "CS 4493 · cumulative GPA",
  );
});

async function importDegree(page: Page, file: object) {
  await page.goto("/");
  await page.getByRole("button", { name: "Open plan", exact: true }).click();
  await page.getByLabel("Import plan JSON").setInputFiles({
    name: "shared-day.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(file)),
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Check and open plan" }).click();
  await expect(page.getByText("93 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Fall 2027");
}

test("unconfirmed work locations need a travel check without exposing the employer", async ({
  page,
}) => {
  await importDegree(page, {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      ...degree,
      settings: {
        ...degree.settings,
        fixed: degree.settings.fixed.map((job) => ({
          ...job,
          meeting: { ...job.meeting, campus: "Other" },
        })),
      },
    },
  });
  await expect(page.locator(".plan-summary")).toContainText(
    "1 / 3 terms timed",
  );
  await expect(page.locator(".plan-summary")).toContainText(
    "Check travel to and from work in Spring 2027",
  );
  await page.getByRole("button", { name: "Week", exact: true }).click();
  await expect(page.locator(".week-view")).toContainText(
    "A work location is unconfirmed",
  );
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const sheet = page.locator(".advising-sheet");
  await expect(sheet).toContainText(
    "shifts with unconfirmed locations in Spring 2027",
  );
  await expect(sheet).not.toContainText("Marietta job");
});

test("a job in a bordering term is visible in the actual week and affects travel", async ({
  page,
}) => {
  const job = {
    label: "Orientation",
    term: "Summer 2027",
    meeting: {
      first: "2027-05-03",
      last: "2027-05-03",
      days: [0],
      start: 625,
      end: 685,
      campus: "Kennesaw",
    },
  };
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      ...degree,
      settings: {
        ...degree.settings,
        fixed: [...degree.settings.fixed, job],
        travel: { between: 45, local: 0, hard: false },
      },
    },
  };
  await importDegree(page, file);
  await page.getByRole("button", { name: "Week", exact: true }).click();
  await page.getByLabel("Week of").selectOption("2027-05-03");
  await expect(page.locator(".week-calendar")).toContainText(
    "Orientation · Summer 2027",
  );
  await expect(page.locator(".week-summary")).toContainText(
    "Travel short by 35 min",
  );
  await page
    .locator(".week-header")
    .getByLabel("Term")
    .selectOption("Summer 2027");
  await expect(page.locator(".week-calendar")).toContainText(
    "CS 3305 · Spring 2027",
  );
  await page.locator(".week-agenda summary").click();
  await expect(page.locator(".week-agenda")).toContainText(
    "CS 3305 · Spring 2027",
  );
  await expect(page.locator(".week-travel")).toContainText("10 min available");
});

test("a blocked section and its term pin can be released separately after a failed solve", async ({
  page,
}) => {
  await open(page);
  await page.getByRole("button", { name: "Week", exact: true }).click();
  await page.getByLabel("CRN for CS 3305").selectOption("SYN-02");
  await page.getByRole("button", { name: "Lock SYN-02 and recompute" }).click();
  await expect(page.locator(".solve-failure")).toContainText(
    "No feasible plan",
    { timeout: 10000 },
  );
  const pins = page.getByRole("group", { name: "Pinned courses" });
  await expect(pins).toContainText("CS 3305 · Spring 2027", { timeout: 2500 });
  await pins
    .getByRole("button", { name: "Release section SYN-02 for CS 3305" })
    .click();
  await expect(
    page.getByRole("button", { name: "Lock SYN-01 and recompute" }),
  ).toBeVisible();
  await expect(pins).toContainText("CS 3305 · Spring 2027");
  await page.getByText("Class preferences", { exact: true }).click();
  await page.getByLabel("Require this start or later").check();
  await expect(page.locator(".solve-failure")).toContainText(
    "No feasible plan",
    { timeout: 10000 },
  );
  await pins.getByRole("button", { name: "Release term for CS 3305" }).click();
  await expect(page.locator(".plan-summary h2")).toHaveText("Spring 2028");
  await expect(pins).toHaveCount(0);
  await expect(page.getByLabel("Require this start or later")).toBeChecked();
});

test("two approved topics retain separate sections and one explicit lock", async ({
  page,
}) => {
  const course = "AMST 3740";
  const term = "Spring 2027";
  const topics = ["Poetry", "Film"];
  const attempts = topics.map((topic, i) => ({
    id: "topic-" + i,
    course,
    term,
    credits: 3,
    topic,
    status: "planned",
    repeatable: true,
    evidence: "Distinct synthetic topics",
  }));
  const sections = topics.map((topic, i) => ({
    course,
    term,
    topic,
    credits: 3,
    status: "open",
    crn: "T-" + i,
    delivery: "asynchronous",
  }));
  await importDegree(page, {
    format: "gradgraph.plan",
    revision: 1,
    timeline: {},
    inputs: {
      ...degree,
      record: {
        ...degree.record,
        attempts: [...degree.record.attempts, ...attempts],
        approvals: [
          {
            kind: "repeat",
            status: "documented",
            start: term,
            until: term,
            courses: [course],
            topic: "Film",
            evidence: "Synthetic repeat override",
          },
        ],
      },
      snapshot: {
        ...degree.snapshot,
        sections: [...degree.snapshot.sections, ...sections],
      },
      settings: {
        ...degree.settings,
        section_locks: { [course]: "T-1" },
        pins: { [course]: term },
      },
    },
  });
  await expect(
    page.getByRole("button", { name: /Details for AMST 3740.*Poetry/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Details for AMST 3740.*Film/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Week", exact: true }).click();
  const poetry = page.getByLabel("CRN for AMST 3740 · Poetry");
  const film = page.getByLabel("CRN for AMST 3740 · Film");
  await expect(poetry).toHaveValue("T-0");
  await expect(poetry.locator("option")).toHaveCount(1);
  await expect(film).toHaveValue("T-1");
  await expect(
    page.getByRole("heading", { name: /AMST 3740.*Locked/ }),
  ).toHaveCount(1);
  await expect(page.getByText(/replaces the lock on T-1/)).toBeVisible();
  await page
    .getByRole("button", { name: "Change lock to T-0 and recompute" })
    .click();
  await expect(
    page.getByRole("heading", { name: /T-0.*Locked/ }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: /T-1.*Locked/ })).toHaveCount(
    0,
  );
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await page.getByText(/Approvals \(1\)/).click();
  await page.getByRole("button", { name: /Edit repeat permission 1/i }).click();
  await expect(
    page
      .locator("form.approval-fields")
      .filter({ has: page.getByLabel("Approval type") }),
  ).toContainText("department repeat override");
  await page.getByLabel("Specific topic (optional)").fill("Theatre");
  await page.getByRole("button", { name: "Save changes" }).click();
  await page.getByRole("button", { name: "Plan", exact: true }).click();
  await expect(
    page.getByText(/needs a department repeat override/).first(),
  ).toBeVisible();
});

test("an archived course keeps its description without claiming current eligibility", async ({
  page,
}) => {
  await open(page);
  await page.getByRole("button", { name: "Graph", exact: true }).click();
  await page.getByLabel("Course to inspect").selectOption("CS 1301");
  const graph = page.locator(".graph-panel");
  await expect(graph).toContainText("Current prerequisites are unconfirmed.");
  await expect(
    graph.getByRole("link", { name: /CS 1301 .*PDF/ }),
  ).toHaveAttribute("href", /#page=511$/);
  await page.getByRole("button", { name: "Check eligibility" }).click();
  const result = graph.locator(".measured");
  await expect(result).toContainText(
    "Confirm current registration requirements for CS 1301",
  );
  await expect(result).not.toContainText("No listed course prerequisites");
  await expect(
    result.getByRole("link", { name: /2017-2018 catalog.*CS 1301/ }),
  ).toHaveAttribute("href", /#page=511$/);
  await page.getByLabel("Course to inspect").selectOption("CS 3642");
  await expect(graph).toContainText("Earlier description");
  await expect(result).toHaveCount(0);
});
