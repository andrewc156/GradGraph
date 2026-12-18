import { test, expect } from "@playwright/test";

test("a whole transcript, distinct grade rules and missing concentration slots", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Load 120-credit example" }).click();
  await expect(page.getByText("120 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await expect(
    page.getByText(/credits applied · Coursework complete/),
  ).toBeVisible();
  const dataStructures = page.locator("details.requirement").filter({
    has: page.locator("summary").filter({ hasText: "CS 3305 ·" }),
  });
  await dataStructures.locator("summary").click();
  await expect(dataStructures).toContainText(
    "CS 3305 · Fall 2027 · B · Posted",
  );
  await page.getByText("T · Technology and science", { exact: true }).click();
  await page.getByText("Additional one-credit lab option").click();
  await expect(page.getByText(/Additional labs ·/)).toContainText("CSE 1321L");
  await expect(
    page.getByText(/Seven hours leave no science surplus/),
  ).toBeVisible();
  await page.getByText("Laboratory science surplus", { exact: true }).click();
  await expect(
    page.getByText(/One surplus credit from core.science/),
  ).toBeVisible();
  await page.getByLabel("Pathway").selectOption("ai");
  await expect(page.getByText(/15 credits remaining/)).toBeVisible();
  const unused = page.locator("details").filter({
    has: page.locator("summary").filter({ hasText: "Unused credit" }),
  });
  await unused.locator("summary").click();
  await expect(unused).toContainText(
    /(SWE|CS) \d{4} · (Fall|Spring|Summer) 20\d{2} · [ABC] · Posted/,
  );
  await expect(unused).not.toContainText(/\b[i-j]\d · /);
  await page.getByText(/AI 3642 · Artificial Intelligence/).click();
  await expect(
    page
      .getByText(/Minimum grade C/)
      .filter({ visible: true })
      .first(),
  ).toBeVisible();
});
test("a waiver moves its hours to the degree minimum without adding a second requirement", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Load 120-credit example" }).click();
  await page.locator(".approvals summary").first().click();
  await page.getByRole("button", { name: "Add approval" }).click();
  const form = page
    .locator("form.approval-fields")
    .filter({ hasText: "Approval type" });
  await form.getByLabel("Approval type").selectOption("waiver");
  await form.getByLabel("Status").selectOption("documented");
  await form.getByLabel("Degree requirement").selectOption("major.CS4850");
  await form.getByLabel("Evidence").fill("Synthetic waiver of the course only");
  await form.getByRole("button", { name: "Save approval" }).click();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  const section = (heading: string) =>
    page.locator("section.panel").filter({
      has: page.getByRole("heading", { name: heading, exact: true }),
    });
  const major = section("Major requirements");
  await expect(major.locator(".tag")).toContainText("37 / 37 cr");
  const waiver = major.locator("details").filter({ hasText: "CS 4850" });
  await waiver.locator("summary").click();
  await expect(waiver).toContainText("Approval 1 waives this requirement");
  await expect(waiver).toContainText("3 replacement credits");
  await expect(section("Free electives").locator(".tag")).toContainText(
    "8 / 8 cr",
  );
  const free = section("Free electives").locator("details.requirement");
  await expect(free).toHaveCount(1);
  await free.locator("summary").first().click();
  await expect(free).toContainText(
    "5 published free-elective credits plus 3 replacement credits",
  );
  await expect(page.getByText("120 / 120 applied")).toBeVisible();
});

test("a projected attempt shows the assumed grade separately from posted work", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nCS3305,Fall 2026,3,IP,KSU,in_progress,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await page.getByRole("button", { name: "Apply import" }).click();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await page.getByLabel("Include projected work").check();
  const rule = page.locator("details.requirement").filter({
    has: page.locator("summary").filter({ hasText: "CS 3305 ·" }),
  });
  await rule.locator("summary").click();
  await expect(rule).toContainText("CS 3305 · Fall 2026 · B · Projected");
  await expect(page.locator(".facts")).toContainText("3In progress");
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await page.getByLabel("Include projected work").uncheck();
  await expect(rule.locator("summary")).toContainText("0 / 3");
  await expect(rule).not.toContainText("Projected");
});

test("Learning Support consumes workload without adding earned hours or GPA points", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nengl0999,Fall 2026,1,A,KSU,completed,\nENGL1101,Fall 2026,3,C,KSU,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await expect(
    page.getByText(/Learning Support counts toward your workload/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  await expect(page.locator(".gpa-terms")).toContainText("2.00");
  const entry = page.locator(".gpa-attempt").filter({ hasText: "ENGL 0999" });
  await expect(entry).toContainText("1 cr · 0 points");
  await expect(entry).toContainText("0 earned hours");
  await expect(entry).toContainText("Excluded from both");
  await expect(entry).toContainText("6.9");
});

test("a confirmed CS transfer elective counts only as free credit", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\ncs3t00,Fall 2026,3,A,transfer,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await expect(
    page.getByText(/Transfer elective at the 3000 level/),
  ).toBeVisible();
  await page.getByLabel("KSU acceptance").selectOption("true");
  await page.getByLabel("KSU confirmed the course code").check();
  await page
    .getByLabel("Evidence", { exact: true })
    .fill("Synthetic evaluation");
  await expect(
    page.getByRole("button", { name: "Apply import" }),
  ).toBeDisabled();
  await expect(page.getByText(/Identify the original course/)).toBeVisible();
  await page.getByLabel("Original course or exam").fill("Intro to computing");
  const confirmed = page.getByLabel("KSU confirmed the course code");
  await expect(confirmed).not.toBeChecked();
  await expect(
    page.getByText(/No elective hours will apply yet/),
  ).toBeVisible();
  await confirmed.check();
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  await expect(page.locator(".record-name")).toContainText("Transfer elective");
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await expect(page.getByText(/CS 3T00: elective credit only/)).toBeVisible();
  await expect(
    page.getByRole("link", { name: /Owl Transfer Credit Database/ }),
  ).toBeVisible();
});

test("possible K credit changes the audit only after KSU posts it", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  const importCredit = async (line: string) => {
    await page.getByRole("button", { name: "Paste or import CSV" }).click();
    await page
      .locator("textarea")
      .fill("course,term,credits,grade,origin,status,topic\n" + line);
    await page.getByRole("button", { name: "Review courses" }).click();
  };
  await importCredit("ENGL1102,Fall 2026,3,C,transfer,completed,");
  await page.getByLabel("KSU acceptance").selectOption("true");
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  const audit = page.getByRole("button", { name: "Audit", exact: true });
  await audit.click();
  const lead = page
    .locator("summary")
    .filter({ hasText: "Check possible K credit for ENGL 1101" });
  await lead.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(/No hours added/)).toBeVisible();
  await expect(
    page.getByRole("link", { name: /2026-2027 · Academic policies §6.12/ }),
  ).toHaveAttribute("href", /#page=106$/);
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await importCredit("ENGL1101,Fall 2026,3,K,KSU,completed,");
  await page.getByLabel("Highest grade minimum confirmed").selectOption("C");
  await page
    .getByPlaceholder("Policy or approval reference")
    .fill("Synthetic Registrar decision");
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("6 / 120 applied")).toBeVisible();
  await audit.click();
  await expect(lead).toHaveCount(0);
  await expect(page.locator(".facts")).toContainText("0Resident");
});

test("record zero academic hours without turning omitted CSV amounts into zero", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      [
        "course,term,credits,grade,origin,status,topic",
        "ENGR3398,Fall 2026,,V,KSU,completed,",
        "IS3397,Fall 2026,0,S,KSU,completed,",
        "BUSA3150,Fall 2026,3,A,KSU,completed,",
      ].join("\n"),
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await expect(page.getByText(/Keep audit or billing hours/)).toBeVisible();
  await expect(page.getByText(/Enter whole credits/)).toBeVisible();
  const apply = page.getByRole("button", { name: "Apply import" });
  await expect(apply).toBeDisabled();
  await page.getByLabel("Credits", { exact: true }).fill("0");
  await apply.click();
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await expect(page.locator(".facts")).toContainText(
    "0Attempted0Earned0In progress0Resident",
  );
  await expect(
    page
      .locator(".note")
      .filter({ hasText: "BUSA 3150 in Fall 2026 has zero academic credit" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  await expect(
    page.locator('.gpa-card[data-scenario="Posted"]'),
  ).not.toContainText("4.00");
});

test("an internship can earn credit while its degree restriction blocks a free elective", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nMKTG3397,Fall 2026,3,S,KSU,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  const link = page.getByRole("link", {
    name: "Limited to BBA business electives",
  });
  await expect(link).toHaveAttribute("href", /#page=1311$/);
  await page.getByRole("button", { name: "Apply import" }).click();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await expect(page.locator(".summary-total")).toContainText("0 / 120");
  await expect(page.locator(".facts")).toContainText("3Earned");
  await expect(
    page.getByText(/MKTG 3397 in Fall 2026 is limited/),
  ).toBeVisible();
  await page.locator("summary").filter({ hasText: "Unused credit" }).click();
  await expect(
    page.getByRole("link", { name: /KSU course entry/ }),
  ).toHaveAttribute("href", /#page=1310$/);
  await expect(link).toHaveAttribute("href", /#page=1311$/);
});

test("a STEM exclusion follows the course code and its year through import", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nENVS2202,Fall 2026,3,A,KSU,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  const restriction = page.getByRole("link", { name: "Excludes STEM majors" });
  await expect(restriction).toHaveAttribute("href", /#page=1003$/);
  await page.getByRole("button", { name: "Apply import" }).click();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await expect(page.locator(".summary-total")).toContainText("0 / 120");
  await expect(page.locator(".facts")).toContainText("3Earned");
  await expect(
    page.getByText(/ENVS 2202 in Fall 2026 excludes STEM/),
  ).toBeVisible();
  await page.locator("summary").filter({ hasText: "Unused credit" }).click();
  await expect(restriction).toHaveAttribute("href", /#page=1003$/);
});

test("preview before apply, remove and undo", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nCSE1321L,Fall 2026,1,B,KSU,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("1 / 120 applied")).toBeVisible();
  await page.locator(".record-editor summary").first().click();
  const source = page.getByRole("link", { name: /KSU course entry/ });
  await expect(source).toHaveAttribute(
    "href",
    /^https:\/\/soar\.kennesaw\.edu\/.+#page=\d+$/,
  );
  await expect(source).toContainText(
    "Programming and Problem Solving I Laboratory",
  );
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("1 / 120 applied")).toBeVisible();
});

test("a documented topic decision stays within its concentration", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Pathway").selectOption("ai");
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nCS4491,Fall 2026,3,A,KSU,completed,Vision for Robotics",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  await page.locator(".approvals summary").first().click();
  await page.getByRole("button", { name: "Add approval" }).click();
  const form = page
    .locator("form.approval-fields")
    .filter({ hasText: "Approval type" });
  await form.getByLabel("Approval type").selectOption("topic");
  await form.getByLabel("Status").selectOption("documented");
  await form.getByLabel("Topic course").fill("CS 4492");
  await form.getByLabel("Specific topic").fill("Vision for Robotics");
  await form.getByLabel("Degree requirement").selectOption("electives.ai");
  await form.getByLabel("Evidence").fill("Synthetic advising decision");
  await form.getByRole("button", { name: "Save approval" }).click();
  await expect(
    form.getByText("Choose a topic course listed for this concentration."),
  ).toBeVisible();
  await form.getByLabel("Topic course").fill("CS 4491");
  await form.getByRole("button", { name: "Save approval" }).click();
  await expect(
    page.getByText("Concentration topic · Documented"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  const row = page
    .locator("details.requirement")
    .filter({ hasText: "Concentration elective" });
  await row.locator("summary").first().click();
  await expect(row.getByText(/Topic approval 1/)).toBeVisible();
  await page.getByLabel("Pathway").selectOption("cyber");
  await expect(row.locator("summary").first()).toContainText(/Review/);
  await expect(row.getByText(/Topic approval 1/)).toHaveCount(0);
});

test("a documented duplicate changes earned credit and preserves both grades", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Pathway").selectOption("ai");
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      [
        "course,term,credits,grade,origin,status,topic",
        "CS3642,Spring 2026,3,A,KSU,completed,",
        "AI3642,Fall 2026,3,B,KSU,completed,",
      ].join("\n"),
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await page.getByLabel("Keep CS 3642 as an unmatched course").check();
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("6 / 120 applied")).toBeVisible();
  await page.locator(".approvals summary").first().click();
  await page.getByRole("button", { name: "Add approval" }).click();
  const form = page
    .locator("form.approval-fields")
    .filter({ hasText: "Approval type" });
  async function enterPair() {
    await form.getByLabel("Approval type").selectOption("duplicate");
    await expect(form.getByLabel("First term")).toHaveCount(0);
    await form.getByLabel("Status").selectOption("documented");
    await form
      .getByLabel("Retained code, duplicate code")
      .fill("ai3642, cs3642");
    await form.getByLabel("Evidence").fill("Synthetic Registrar credit ruling");
    await form.getByRole("button", { name: "Save approval" }).click();
  }
  await enterPair();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  await expect(form).toHaveCount(0);
  await page.getByRole("button", { name: "Add approval" }).click();
  await enterPair();
  await expect(form.getByRole("alert")).toContainText("only one documented");
  await form.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  const old = page.locator(".gpa-attempt").filter({ hasText: "CS 3642" });
  await expect(old).toContainText("0 earned hours");
  await expect(old).toContainText("12 points");
  await expect(old).toContainText("Documented duplicate");
  const retained = page
    .locator(".gpa-attempt")
    .filter({ hasText: "AI 3642 · B" });
  await expect(retained).toContainText("3 earned hours");
  await expect(retained).toContainText("9 points");
});

test("grade evidence follows the selected degree, including archived PDF pages", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  async function grade(
    year: string,
    name: string,
    expected: string,
    url: RegExp,
  ) {
    await page.getByLabel("Catalog on record").selectOption(year);
    const row = page
      .locator("details.requirement")
      .filter({ has: page.locator("summary").filter({ hasText: name }) });
    await expect(row).toHaveCount(1);
    const link = row.getByRole("link", {
      name: year + " grade rule",
      includeHidden: true,
    });
    await expect(link).toHaveAttribute("href", url);
    if (!(await row.evaluate((el) => el.hasAttribute("open"))))
      await row.locator(":scope > summary").click();
    await expect(row).toContainText("Minimum grade " + expected);
    await expect(link).toBeVisible();
  }
  await grade("2026-2027", "CSE 1321 ·", "C", /catoid=84&navoid=9273$/);
  await grade("2025-2026", "CSE 1321 ·", "B", /catoid=79&poid=10777/);
  await grade("2017-2018", "CS 4850 ·", "C", /catalog\.pdf#page=51$/);
  await grade("2017-2018", "Area A2 ·", "D", /catalog\.pdf#page=43$/);
  await grade("2017-2018", "Area D2 ·", "D", /catalog\.pdf#page=43$/);
  const science = page
    .locator("details.requirement")
    .filter({ hasText: "Area D2 · Lab sciences" });
  await expect(
    science.getByRole("link", { name: "2017-2018 BSCS requirements" }),
  ).toHaveAttribute("href", /catoid=34&poid=3897/);
  await expect(science).toContainText("PHYS 2211");
  await expect(
    science.getByRole("link", { name: "2017-2018 · Area D2" }),
  ).toHaveAttribute("href", /catalog\.pdf#page=93$/);
  await grade("2016-2017", "Area A2 ·", "D", /catoid=29&navoid=2335$/);
});

test("a non-letter approved at C still needs confirmation for 2025–26 programming", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Catalog on record").selectOption("2025-2026");
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nCSE1322,Fall 2025,3,T,transfer,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await page.getByLabel("KSU acceptance").selectOption("true");
  await page.getByLabel("Highest grade minimum confirmed").selectOption("C");
  await page
    .getByPlaceholder("Policy or approval reference")
    .fill("Documented minimum");
  await page.getByRole("button", { name: "Apply import" }).click();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  const row = page.locator("details.requirement").filter({
    has: page.locator("summary").filter({ hasText: "CSE 1322 ·" }),
  });
  await expect(row).toContainText("Ask whether T meets the B minimum");
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await page.locator(".record-editor summary").first().click();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByLabel("Highest grade minimum confirmed").selectOption("B");
  await page.getByRole("button", { name: "Save changes" }).click();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await expect(row.locator("summary")).toContainText("3 / 3");
  await expect(row).not.toContainText("Ask whether T meets the B minimum");
});

test("an exception shows its published and effective minima only in its own catalog", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Catalog on record").selectOption("2025-2026");
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nCSE1322,Fall 2025,3,C,KSU,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await page.getByRole("button", { name: "Apply import" }).click();
  await page.locator(".approvals summary").first().click();
  await page.getByRole("button", { name: "Add approval" }).click();
  const form = page
    .locator("form.approval-fields")
    .filter({ hasText: "Approval type" });
  await form.getByLabel("Approval type").selectOption("progression");
  await form.getByLabel("Status").selectOption("documented");
  await expect(form.getByLabel("Catalog covered")).toHaveValue("2025-2026");
  await form.getByLabel("Courses covered").fill("CSE 1322");
  await form.getByLabel("Degree requirement").selectOption("field.CSE1322");
  await form.getByLabel("Evidence").fill("Synthetic approval");
  await form.getByRole("button", { name: "Save approval" }).click();
  await expect(page.locator(".approvals")).toContainText("2025-2026 only");
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  const rule = page.locator("details.requirement").filter({
    has: page.locator("summary").filter({ hasText: "CSE 1322 ·" }),
  });
  await rule.locator("summary").click();
  await expect(
    rule.getByText(/Published minimum grade B. Approval 1 permits C/),
  ).toBeVisible();
  await expect(rule.locator("summary")).toContainText("3 / 3");
  await page.getByLabel("Catalog on record").selectOption("2024-2025");
  await expect(rule.locator("summary")).toContainText("0 / 3");
  await expect(rule).not.toContainText("Approval 1");
  await expect(
    page.getByText(/covers 2025-2026. Would KSU/).first(),
  ).toBeVisible();
});

test("a distinct topic links to the repeat note and accepts its variable credits", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Add course" }).click();
  const editor = page.locator(".record-compose");
  await editor.getByLabel("Course code or title").fill("CYBR 4490");
  await editor.getByLabel("Term", { exact: true }).fill("Fall 2026");
  await editor.getByLabel("Credits", { exact: true }).fill("2");
  await editor
    .getByRole("combobox", { name: "Grade", exact: true })
    .selectOption("A");
  await editor.getByText("Topic, evidence and exceptions").click();
  await expect(
    editor.getByRole("link", { name: /CYBR 4490 .* Repeat credit/ }),
  ).toHaveAttribute("href", /#page=873$/);
  await editor
    .getByLabel("Topic", { exact: true })
    .fill("Synthetic case study");
  await editor
    .getByLabel("Evidence", { exact: true })
    .fill("Distinct content confirmed");
  await editor.getByLabel(/Separate credit for documented/).check();
  await page.getByRole("button", { name: "Save course", exact: true }).click();
  await expect(page.getByText("2 / 120 applied")).toBeVisible();
});

test("repeat evidence follows the attempt across individual course pages and PDF editions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Catalog on record").selectOption("2025-2026");
  await page.getByRole("button", { name: "Add course" }).click();
  const editor = page.locator(".record-compose");
  const term = editor.getByLabel("Term", { exact: true });
  await term.fill("Fall 2025");
  await editor
    .getByLabel("Course code or title")
    .fill("American Popular Culture");
  await page
    .getByRole("button", { name: /AMST 3740 American Popular Culture/ })
    .click();
  await editor.getByText("Topic, evidence and exceptions").click();
  const rule = editor.getByRole("link", { name: /AMST 3740 .* Repeat credit/ });
  await expect(rule).toHaveAttribute("href", /catoid=79&coid=125808$/);
  await expect(editor).toContainText("entirely different content");
  await term.fill("Spring 2017");
  await expect(rule).toHaveAttribute("href", /catoid=29&coid=48186$/);
  await term.fill("Fall 2024");
  await expect(rule).toHaveAttribute(
    "href",
    /2024-2025-undergrad-catalog\.pdf#page=\d+$/,
  );
  await term.fill("Fall 2025");
  await editor
    .getByRole("combobox", { name: "Grade", exact: true })
    .selectOption("A");
  await editor.getByLabel("Topic", { exact: true }).fill("Advertising");
  await editor
    .getByLabel("Evidence", { exact: true })
    .fill("Distinct syllabus verified");
  await editor.getByLabel(/Separate credit for documented/).check();
  await page.getByRole("button", { name: "Save course", exact: true }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
});

test("search a course beyond the degree lists and correct a mismatched hour claim", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Add course" }).click();
  const search = page.getByLabel("Course code or title");
  await search.fill("history of georgia");
  await page
    .getByRole("button", { name: /HIST 3304 History of Georgia/ })
    .click();
  const editor = page.locator(".record-compose");
  await expect(
    editor.getByRole("link", { name: /History of Georgia/ }),
  ).toHaveAttribute("href", /#page=1086$/);
  await editor.getByLabel("Term", { exact: true }).fill("Fall 2026");
  await expect(editor.getByLabel("Credits", { exact: true })).toHaveValue("3");
  await editor.getByLabel("Credits", { exact: true }).fill("5");
  await editor
    .getByRole("combobox", { name: "Grade", exact: true })
    .selectOption("A");
  await expect(editor).toContainText("Published hours");
  await page.getByRole("button", { name: "Save course", exact: true }).click();
  await page.locator(".record-list summary").first().click();
  await expect(page.locator(".record-detail")).toContainText(
    "Published hours are 3",
  );
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await editor.getByLabel("Credits", { exact: true }).fill("3");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
});

test("unmatched work needs a documented amount, which clears on a term change", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Add course" }).click();
  const editor = page.locator(".record-compose");
  await editor.getByLabel("Course code or title").fill("XTRA 2000");
  await editor.getByLabel(/Keep XTRA 2000/).check();
  await editor.getByLabel("Term", { exact: true }).fill("Fall 2026");
  await editor.getByLabel("Credits", { exact: true }).fill("3");
  await editor
    .getByRole("combobox", { name: "Grade", exact: true })
    .selectOption("A");
  await page.getByRole("button", { name: "Save course", exact: true }).click();
  await page.locator(".record-list summary").first().click();
  await expect(page.locator(".record-detail")).toContainText(
    "no matching credit entry",
  );
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await editor.locator("summary").click();
  const credit = editor.getByLabel(/KSU confirmed the course code/);
  await credit.check();
  await editor
    .getByLabel("Evidence", { exact: true })
    .fill("Synthetic verification");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  const details = page.locator(".record-list details").first();
  if (!(await details.evaluate((el) => el.hasAttribute("open"))))
    await details.locator("summary").click();
  await details.getByRole("button", { name: "Edit", exact: true }).click();
  await expect(credit).toBeChecked();
  await editor.getByLabel("Term", { exact: true }).fill("Spring 2026");
  await expect(credit).not.toBeChecked();
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
});

test("an archived free elective links to its own term's hours on both the record and audit", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      "course,term,credits,grade,origin,status,topic\nBUSA1000,Fall 2024,3,A,KSU,completed,",
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await expect(page.locator(".record-compose")).toContainText(
    "another academic year",
  );
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  await page.locator(".record-list summary").first().click();
  const citation = page.getByRole("link", {
    name: /Introduction to Business · KSU course entry/,
  });
  await expect(citation).toHaveAttribute("href", /#page=833$/);
  await expect(page.locator(".record-detail")).toContainText(
    "2024-2025 · Published hours 3",
  );
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await page
    .locator("details.requirement")
    .filter({ hasText: "BUSA 1000" })
    .locator("summary")
    .first()
    .click();
  await expect(citation).toHaveAttribute("href", /#page=833$/);
  await expect(page.getByLabel("Catalog on record")).toHaveValue("2026-2027");
});

test("an unsupported credit value keeps the GPA switch provisional", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  const courses = [
    "ENGL 1101",
    "ENGL 1102",
    "MATH 1113",
    "CS 3305",
    "CS 3502",
    "CS 3503",
    "CS 4504",
    "POLS 1101",
    "HIST 2111",
    "XTRA 3000",
  ];
  await page
    .locator("textarea")
    .fill(
      [
        "course,term,credits,grade,origin,status,topic",
        ...courses.map((code) => code + ",Fall 2026,3,B,KSU,completed,"),
      ].join("\n"),
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await page.getByRole("button", { name: /10\. XTRA 3000/ }).click();
  await page.getByLabel("Keep XTRA 3000 as an unmatched course").check();
  await page.getByRole("button", { name: "Apply import" }).click();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  const card = page.locator('.gpa-card[data-scenario="Posted"]');
  await expect(card).toContainText("Only 27 of 30 qualifying KSU hours");
  await expect(card).toContainText("Needs credit review");
  await expect(card).toContainText("3.00");
  await expect(card).not.toContainText("Meets 2.00");
  await page.getByRole("button", { name: "Record", exact: true }).click();
  const entry = page
    .locator(".record-list details")
    .filter({ hasText: "XTRA 3000" })
    .last();
  await entry.locator("summary").first().click();
  await entry.getByRole("button", { name: "Edit", exact: true }).click();
  const editor = page.locator(".record-compose");
  await editor.locator("summary").click();
  await editor.getByLabel(/KSU confirmed the course code/).check();
  await editor
    .getByLabel("Evidence", { exact: true })
    .fill("Synthetic verification");
  await page.getByRole("button", { name: "Save changes" }).click();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  await expect(card).toContainText("Meets 2.00 · institutional");
  await expect(card).not.toContainText("Needs credit review");
});

test("directed study credit stays visible above the three-hour free limit", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      [
        "course,term,credits,grade,origin,status,topic",
        "MATH4400,Fall 2026,3,A,KSU,completed,",
        "PSYC4401,Fall 2026,3,A,KSU,completed,",
      ].join("\n"),
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await expect(
    page.getByText(/2.13 limits directed study to 10/),
  ).toBeVisible();
  await expect(
    page.getByText(/Fall 2026 has 6 directed study hours/),
  ).toBeVisible();
  await page.locator("summary").filter({ hasText: "Unused credit" }).click();
  await expect(page.getByText(/Unused directed study credit/)).toBeVisible();
});

test("a credit decision can retain the lower grade with both grades in the GPA", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Paste or import CSV" }).click();
  await page
    .locator("textarea")
    .fill(
      [
        "course,term,credits,grade,origin,status,topic",
        "MGT4476,Fall 2026,3,C,KSU,completed,",
        "MKTG4476,Fall 2026,3,A,KSU,completed,",
      ].join("\n"),
    );
  await page.getByRole("button", { name: "Review courses" }).click();
  await page.getByRole("button", { name: "Apply import" }).click();
  await expect(page.getByText("3 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  const earlier = page
    .locator(".gpa-attempt")
    .filter({ hasText: "MGT 4476 · C" });
  const other = page
    .locator(".gpa-attempt")
    .filter({ hasText: "MKTG 4476 · A" });
  await expect(earlier).toContainText("0 earned hours");
  await expect(earlier).toContainText("Retained MKTG 4476");
  await expect(other).toContainText("3 earned hours");
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await page.locator(".approvals summary").first().click();
  await page.getByRole("button", { name: "Add approval" }).click();
  const form = page
    .locator("form.approval-fields")
    .filter({ hasText: "Approval type" });
  await form.getByLabel("Approval type").selectOption("duplicate");
  await form.getByLabel("Status").selectOption("documented");
  await form
    .getByLabel("Retained code, duplicate code")
    .fill("MGT4476, MKTG4476");
  await form.getByLabel("Evidence").fill("Synthetic choice of grade to retain");
  await form.getByRole("button", { name: "Save approval" }).click();
  await page.getByRole("button", { name: "GPA", exact: true }).click();
  await expect(earlier).toContainText("3 earned hours");
  await expect(earlier).toContainText("6 points");
  await expect(other).toContainText("0 earned hours");
  await expect(other).toContainText("12 points");
  await expect(other).toContainText("Documented duplicate");
  await expect(page.locator('.gpa-card[data-scenario="Posted"]')).toContainText(
    "3.00",
  );
});

test("course hours are checked locally against the selected edition, including a missing fall listing", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (req) => {
    if (
      req.url().includes("credit-checks") ||
      req.url().includes("kennesaw.edu")
    )
      requests.push(req.url());
  });
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  const summary = page.getByText(
    "Check 2026-2027 course hours and programming grades",
    {
      exact: true,
    },
  );
  await expect(summary).toBeVisible();
  expect(requests).toEqual([]);
  await summary.focus();
  await page.keyboard.press("Enter");
  const choice = page.getByLabel("Degree or core course");
  await choice.selectOption("CS 3305");
  const view = page.locator("details").filter({ has: choice });
  await expect(view).toContainText("Catalog · 3 cr");
  await expect(view).toContainText("Fall 2026 · 3 cr");
  await expect(view).toContainText("Grades for CSE 1322 and CSE 1322L");
  await expect(view).toContainText("No grade specified for this route");
  await expect(view).toContainText(
    "Fall 2026 registration listing · C or better",
  );
  await expect(
    view.getByRole("link", { name: /Course entry/ }),
  ).toHaveAttribute("href", /soar\.kennesaw\.edu.*#page=\d+/);
  for (const [term, id] of [
    ["Fall 2026", "202608"],
    ["Spring 2027", "202701"],
    ["Summer 2027", "202705"],
  ]) {
    const source = view.getByRole("link", {
      name: "Owl Express · CS 3305 · " + term,
      exact: true,
    });
    await expect(source).toHaveText("Owl Express");
    await expect(
      view.getByText(term + " · 3 cr", { exact: false }),
    ).toContainText(/Captured \d{4}-\d\d-\d\d/);
    await expect(source).toHaveAttribute(
      "href",
      new RegExp("cat_term_in=" + id + "&crse_numb_in=3305&subj_code_in=CS"),
    );
    await expect(view).toContainText(term + " · 3 cr");
  }
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await page.getByLabel("Catalog on record").selectOption("2016-2017");
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await page
    .getByText("Check 2016-2017 course hours and programming grades", {
      exact: true,
    })
    .click();
  await choice.selectOption("CS 4472");
  await expect(view).toContainText("Catalog · 3 cr");
  await expect(view).toContainText("Fall 2016 · No listing");
  await expect(view).toContainText("Spring 2017 · No listing");
  await expect(view).toContainText("Summer 2017 · No listing");
  await expect(
    view.getByRole("link", { name: /Owl Express · CS 4472/ }),
  ).toHaveCount(3);
  await expect(view).toContainText("The degree option is unchanged.");
  await expect(view).not.toContainText("Fall 2026");
  await choice.selectOption("CS 3304");
  await expect(view).toContainText("Fall 2016 · 4 cr");
  await expect(view).toContainText(
    "The semester and catalog credit options agree.",
  );
  expect(requests.map((url) => new URL(url).pathname)).toEqual([
    "/catalogs/2026-2027/credit-checks",
    "/catalogs/2016-2017/credit-checks",
  ]);
});

test("the change from CHNS to CHIN keeps each semester's missing listing separate", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Catalog on record").selectOption("2018-2019");
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await page
    .getByText("Check 2018-2019 course hours and programming grades", {
      exact: true,
    })
    .click();
  const choice = page.getByLabel("Degree or core course");
  const view = page.locator("details").filter({ has: choice });
  await expect(view).toContainText(
    "357 of 363 semester checks match the catalog hours",
  );
  await expect(view).toContainText("6 without a listing");
  await choice.selectOption({ label: "CHIN 1002 · No listing in Fall 2018" });
  await expect(view).toContainText("Fall 2018 · No listing");
  await expect(view).toContainText("Spring 2019 · 3 cr");
  await expect(view).toContainText("Summer 2019 · 3 cr");
  await choice.selectOption({
    label: "CHNS 1002 · No listing in Spring 2019, Summer 2019",
  });
  await expect(view).toContainText("Fall 2018 · 3 cr");
  await expect(view).toContainText("Spring 2019 · No listing");
  await expect(view).toContainText("Summer 2019 · No listing");
});

test("a confirmed KSU topic uses only the semester hours for that topic", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Add course" }).click();
  const editor = page.locator(".record-compose");
  await editor.getByLabel("Course code or title").fill("CS 2290");
  const term = editor.getByLabel("Term", { exact: true });
  await term.fill("Fall 2026");
  const semester = editor.getByRole("link", {
    name: /Owl Express · 1, 2, 3 hours/,
  });
  await expect(semester).toHaveAttribute(
    "href",
    /cat_term_in=202608&crse_numb_in=2290&subj_code_in=CS/,
  );
  const credits = editor.getByLabel("Credits", { exact: true });
  await expect(credits).toHaveValue("");
  await credits.fill("2");
  await editor
    .getByRole("combobox", { name: "Grade", exact: true })
    .selectOption("B");
  await page.getByRole("button", { name: "Save course", exact: true }).click();
  await page.locator(".record-list summary").first().click();
  await expect(page.locator(".record-detail")).toContainText("Enter the topic");
  await expect(page.getByText("0 / 120 applied")).toBeVisible();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  const credit = editor.getByLabel(/KSU confirmed the course code/);
  const topic = editor.getByLabel("Topic", { exact: true });
  await topic.fill("Example");
  await editor
    .getByLabel("Evidence", { exact: true })
    .fill("Synthetic confirmation");
  await credit.check();
  await topic.fill("Second example");
  await expect(credit).not.toBeChecked();
  await term.fill("Spring 2027");
  await expect(semester).toHaveAttribute("href", /cat_term_in=202701/);
  await credit.check();
  await term.fill("Fall 2027");
  await expect(credit).not.toBeChecked();
  await expect(semester).toHaveCount(0);
  await term.fill("Fall 2026");
  await credit.check();
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("2 / 120 applied")).toBeVisible();
  const row = page.locator(".record-list details").first();
  if (!(await row.evaluate((el) => el.hasAttribute("open"))))
    await row.locator("summary").click();
  await expect(row.getByRole("link", { name: /Owl Express/ })).toHaveAttribute(
    "href",
    /cat_term_in=202608/,
  );
});

for (const [year, fall, following] of [
  [2018, "B", "C"],
  [2020, "C", "B"],
] as const) {
  const edition = year + "-" + (year + 1);
  test(
    "CS 3410 distinguishes the " +
      edition +
      " registration change from the degree minimum",
    async ({ page }) => {
      await page.goto("/");
      await page.getByRole("button", { name: "New plan" }).click();
      await page.getByLabel("Catalog on record").selectOption(edition);
      await page.getByRole("button", { name: "Audit", exact: true }).click();
      await page
        .getByText(
          "Check " + edition + " course hours and programming grades",
          { exact: true },
        )
        .click();
      const choice = page.getByLabel("Degree or core course");
      const view = page.locator("details").filter({ has: choice });
      await choice.selectOption("CS 3410");
      await expect(view).toContainText("BSCS requirement · B or better");
      await expect(view).toContainText("CS 3410 course entry · B or better");
      await expect(view).toContainText(
        "Fall " + year + " registration listing · " + fall + " or better",
      );
      await expect(view).toContainText(
        "Spring " +
          (year + 1) +
          " registration listing · " +
          following +
          " or better",
      );
      await expect(view).toContainText(
        "Summer " +
          (year + 1) +
          " registration listing · " +
          following +
          " or better",
      );
      await expect(view).toContainText(
        "The listed grade changed during this academic year",
      );
      await expect(view).toContainText(
        "A registration minimum cannot change the degree requirement",
      );
      await choice.selectOption("CS 3503");
      await expect(view).not.toContainText(
        "The listed grade changed during this academic year",
      );
    },
  );
}

test("CS 3410 shows the 2019 registration conflict without changing the catalog", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Catalog on record").selectOption("2019-2020");
  await page.getByRole("button", { name: "Audit", exact: true }).click();
  await page
    .getByText("Check 2019-2020 course hours and programming grades", {
      exact: true,
    })
    .click();
  const choice = page.getByLabel("Degree or core course");
  const view = page.locator("details").filter({ has: choice });
  await choice.selectOption("CS 3410");
  await expect(view).toContainText("Grades for CSE 1322 and CSE 1322L");
  await expect(view).toContainText("BSCS requirement · B or better");
  await expect(view).toContainText("CS 3410 course entry · B or better");
  await expect(view).toContainText(
    "Fall 2019 registration listing · C or better",
  );
  await expect(view).toContainText(
    "course entry and registration listing disagree",
  );
  await choice.selectOption("CSE 1322");
  await expect(view).toContainText("BSCS requirement · C or better");
  await expect(view).toContainText(
    "Fall 2019 registration listing · B or better",
  );
  await expect(view).not.toContainText(
    "course entry and registration listing disagree",
  );
  await page.getByRole("button", { name: "Record", exact: true }).click();
  await expect(page.getByLabel("Catalog on record")).toHaveValue("2019-2020");
});

test("a higher 2020 math allocation flags the source disagreement only while used", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByRole("button", { name: "Load 120-credit example" }).click();
  await expect(page.getByText("120 / 120 applied")).toBeVisible();
  await page.getByLabel("Catalog on record").selectOption("2020-2021");
  const record = page.getByRole("button", { name: "Record", exact: true });
  const audit = page.getByRole("button", { name: "Audit", exact: true });
  const pins = page.locator(".approvals");
  await pins.locator("summary").first().click();
  await expect(pins).toContainText("Degree pins · 2020-2021");
  const course = pins.getByRole("combobox", { name: "Course attempt" });
  const calculus = course.locator("option").filter({ hasText: "MATH 1190" });
  await course.selectOption({ label: await calculus.innerText() });
  await pins.getByLabel("Apply to requirement").selectOption("core.math");
  await pins.getByRole("button", { name: "Set or replace pin" }).click();
  const remove = pins.getByRole("button", { name: /Unpin MATH 1190/ });
  await expect(remove).toBeVisible();
  await audit.click();
  const a2 = page
    .locator("details.requirement")
    .filter({ hasText: "Area A2 ·" });
  const question = "Does MATH 1190 count in A2 for 2020–21?";
  await expect(a2).toContainText(question);
  await a2.locator("summary").first().click();
  await expect(
    a2.getByRole("link", { name: "2020-2021 BSCS requirements" }),
  ).toHaveAttribute("href", /catoid=51&poid=5943/);
  await record.click();
  await pins.locator("summary").first().click();
  await remove.click();
  await audit.click();
  await expect(a2).toContainText("MATH 1113");
  await expect(a2).not.toContainText(question);
});

test("the two field experience credit choices preserve the original rule and separate awards", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New plan" }).click();
  for (const [term, label, applied, url] of [
    ["Spring 2026", "First project", 3, /catoid=79&coid=129382$/],
    ["Fall 2026", "Second project", 5, /#page=1184$/],
  ] as const) {
    await page.getByRole("button", { name: "Add course" }).click();
    const editor = page.locator(".record-compose");
    await editor.getByLabel("Term", { exact: true }).fill(term);
    await editor.getByLabel("Course code or title").fill("IS 3397");
    const amount = editor.getByLabel("Credits", { exact: true });
    await amount.fill("0");
    await editor
      .getByRole("combobox", { name: "Grade", exact: true })
      .selectOption("A");
    await editor.getByText("Topic, evidence and exceptions").click();
    await expect(
      editor.getByRole("link", { name: /IS 3397 .* Repeat credit/ }),
    ).toHaveAttribute("href", url);
    const separate = editor.getByLabel(
      /Separate credit for a distinct experience with 150 documented field hours/,
    );
    await expect(separate).toBeDisabled();
    await amount.fill("3");
    await editor.getByLabel("Field experience", { exact: true }).fill(label);
    await editor
      .getByLabel("Evidence", { exact: true })
      .fill("Synthetic 150-hour award");
    await separate.check();
    await page
      .getByRole("button", { name: "Save course", exact: true })
      .click();
    await expect(page.getByText(applied + " / 120 applied")).toBeVisible();
  }
});
