import { expect, test } from "vitest";
import { draft, importRows, readCSV, review, template } from "./recordImport";
import { attemptSchema, repeatPolicy, zeroOption } from "./recordTypes";

const courses = {
  "CSE 1321": { code: "CSE 1321", title: "Programming I", credits: 3 },
  "CSE 1321L": { code: "CSE 1321L", title: "Programming I Lab", credits: 1 },
  "BIOL 1107K": { code: "BIOL 1107K", title: "Biology", credits: 4 },
};

test("pasted codes retain lab suffixes, repeats and catalog hours without inventing grades", () => {
  const rows = importRows(
    " cse1321l\r\n\nBIOL   1107k\nCSE 1321L",
    courses,
    "codes",
    "fall2025",
  );
  expect(rows.map((row) => [row.course, row.credits])).toEqual([
    ["CSE 1321L", "1"],
    ["BIOL 1107K", "4"],
    ["CSE 1321L", "1"],
  ]);
  expect(rows[0].id).not.toBe(rows[2].id);
  expect(review(rows[0], courses).errors.grade).toBeTruthy();
  expect(review({ ...rows[0], grade: "B" }, courses).attempt).toMatchObject({
    term: "Fall 2025",
    course: "CSE 1321L",
    credits: 1,
    grade: "B",
    origin: "KSU",
  });
});

test.each([
  "ENGL 0999",
  "MATH 0989",
  "MATH 0998",
  "MATH 0997",
  "MATH 0999",
  "STAT 0996",
])("CSV keeps the leading zero for %s and the reported grade", (code) => {
  const hours = code === "MATH 0989" ? 3 : 1;
  const term = ["MATH 0989", "MATH 0998"].includes(code)
    ? "Fall 2022"
    : "Fall 2026";
  const book = { [code]: { code, title: "Learning Support", credits: hours } };
  const [entry] = importRows(
    template +
      code.toLowerCase().replace(" ", "") +
      "," +
      term +
      "," +
      hours +
      ",F,KSU,completed,",
    book,
    "csv",
  );
  expect(review(entry, book).attempt).toMatchObject({
    course: code,
    credits: hours,
    grade: "F",
    term,
  });
});

test.each(["ENGL 0989", "CS 0997", "MATH 0999L", "STAT 0999"])(
  "an unknown support code %s needs correction",
  (code) => {
    expect(attemptSchema.shape.course.safeParse(code).success).toBe(false);
  },
);

test("a template import preserves quoted text and leaves transfer acceptance unresolved", () => {
  expect(template).toBe("course,term,credits,grade,origin,status,topic\r\n");
  const [row] = importRows(
    "\uFEFF" +
      template +
      'CSE1321,SPRING 2026,3,t,Transfer,Completed,"I, ""lab"""',
    courses,
    "csv",
  );
  expect(review(row, courses).attempt).toMatchObject({
    course: "CSE 1321",
    grade: "T",
    origin: "transfer",
    accepted: null,
    topic: 'I, "lab"',
  });
});

test("ambiguous and missing courses need a choice before applying", () => {
  const [ambiguous, unknown] = importRows(
    "Programming I\nART 1001",
    courses,
    "codes",
    "Fall 2026",
  );
  const planned = { ...ambiguous, status: "planned", credits: "1" };
  expect(review(planned, courses).errors.course).toMatch(/Multiple/);
  expect(
    review({ ...planned, course: "CSE 1321L" }, courses).attempt?.grade,
  ).toBeNull();
  const outside = { ...unknown, grade: "A", credits: "3" };
  expect(review(outside, courses).attempt).toBeUndefined();
  expect(review({ ...outside, unmatched: true }, courses).attempt?.course).toBe(
    "ART 1001",
  );
});

test("invalid cells remain editable until all fields pass", () => {
  const [row] = importRows(
    template + "cse1321,Winter 2026,0x3,Z,local,late,",
    courses,
    "csv",
  );
  expect(review(row, courses).errors).toMatchObject({
    term: expect.any(String),
    credits: expect.any(String),
    grade: expect.any(String),
    origin: expect.any(String),
    status: expect.any(String),
  });
  expect(
    review(
      {
        ...row,
        term: "Summer2026",
        credits: "3",
        grade: "K",
        status: "completed",
        origin: "exam",
        accepted: true,
      },
      courses,
    ).attempt,
  ).toMatchObject({
    term: "Summer 2026",
    credits: 3,
    origin: "exam",
    accepted: true,
  });
});

test("only a documented passing non-letter can clear a confirmed grade minimum", () => {
  const credit = {
    id: "transfer",
    course: "CSE1322",
    term: "Fall 2025",
    credits: 3,
    grade: "T",
    origin: "transfer",
    accepted: true,
    evidence: "Official evaluation",
  };
  for (const approved of [false, true, "C", "B", "A"]) {
    expect(attemptSchema.parse({ ...credit, approved }).approved).toEqual(
      approved,
    );
  }
  for (const invalid of [
    { approved: "D" },
    { approved: "B", evidence: "" },
    { approved: "B", grade: "A" },
    { approved: "C", grade: "W" },
  ])
    expect(attemptSchema.safeParse({ ...credit, ...invalid }).success).toBe(
      false,
    );
});

test.each([1, 2, 3])(
  "a %i-credit CYBR topic follows the attendance year",
  (credits) => {
    const topic = {
      id: "project",
      course: "CYBR 4490",
      term: "Summer 2027",
      grade: "A",
      topic: "New subject",
      repeatable: true,
      credits,
      evidence: "Synthetic chair confirmation",
    };
    expect(attemptSchema.safeParse(topic).success).toBe(true);
    for (const invalid of [
      { credits: 4 },
      { term: "Fall 2027" },
      { topic: "" },
      { evidence: "" },
    ]) {
      expect(attemptSchema.safeParse({ ...topic, ...invalid }).success).toBe(
        false,
      );
    }
  },
);

test("documented exceptions and strict input types match the planner", () => {
  const attempt = {
    id: "test",
    course: "cse1321",
    term: "Fall 2025",
    grade: "A",
    credits: 3,
  };
  expect(attemptSchema.parse(attempt)).toMatchObject({
    course: "CSE 1321",
    status: "completed",
    accepted: null,
  });
  for (const invalid of [
    { credits: "3" },
    { credits: 19 },
    { grade: null },
    { accepted: false },
    { approved: true },
    { renewal: true },
    { repeatable: true, evidence: "policy" },
    { repeatable: true, evidence: "policy", topic: "Robotics" },
    { id: "?" },
    { topic: "a".repeat(101) },
    { student: "extra" },
  ])
    expect(attemptSchema.safeParse({ ...attempt, ...invalid }).success).toBe(
      false,
    );
  const documented = attemptSchema.parse({
    ...attempt,
    course: "AMST 4490",
    term: "Fall 2024",
    repeatable: true,
    topic: "Comedy",
    evidence: "Separate syllabus",
  });
  expect(review(draft(documented), courses).attempt).toEqual(documented);
});

test.each(["=1+2", " +1", "\t-5", "@SUM(A1)"])(
  "flags spreadsheet prefixes for correction %s",
  (topic) => {
    const [row] = importRows(
      template + "CSE1321,Fall 2025,3,A,KSU,completed," + topic,
      courses,
      "csv",
    );
    expect(review(row, courses).attempt).toBeUndefined();
    expect(review({ ...row, topic: "Circuits" }, courses).attempt?.topic).toBe(
      "Circuits",
    );
  },
);

test("rejects malformed CSV, binary data and size limits before review", () => {
  for (const input of [
    "",
    template,
    "course,grade\nCSE1321,A",
    template + "CS,term,3,A,KSU,completed,x,y",
    template + '"CSE',
    template + "\0",
  ])
    expect(() => importRows(input, courses, "csv")).toThrow();
  expect(() => importRows("CSE1321\n".repeat(301), courses, "codes")).toThrow(
    /300/,
  );
  expect(() => importRows("é".repeat(131073), courses, "codes")).toThrow(/256/);
});

test("checks file type, size and UTF-8 before parsing CSV", async () => {
  await expect(
    readCSV(new File([template], "courses.CSV", { type: "text/csv" })),
  ).resolves.toBe(template);
  for (const file of [
    new File([template], "courses.xlsx"),
    new File([template], "courses.csv", { type: "image/png" }),
    new File([new Uint8Array([255])], "courses.csv"),
    new File(["a".repeat(262145)], "courses.csv"),
  ])
    await expect(readCSV(file)).rejects.toThrow();
});

const outsideDegree = {
  "CYBR 3397": {
    code: "CYBR 3397",
    title: "Experiential Learning in Cybersecurity",
    credits: 3,
    variable: [3, 6, 9],
    hours_year: "2026-2027",
  },
  "BUSA 1000": {
    code: "BUSA 1000",
    title: "Introduction to Business",
    credits: 2,
    hours_year: "2026-2027",
  },
};

test("paste requests the actual amount for variable hours and other instruction years", () => {
  const amounts = (term: string) =>
    importRows("CYBR3397\nBUSA1000", outsideDegree, "codes", term).map(
      (r) => r.credits,
    );
  expect(amounts("Fall 2026")).toEqual(["", "2"]);
  expect(amounts("Summer 2027")).toEqual(["", "2"]);
  expect(amounts("spring2027")).toEqual(["", "2"]);
  expect(amounts("Fall 2024")).toEqual(["", ""]);
  expect(amounts("")).toEqual(["", ""]);
  const [old] = importRows(
    template + "BUSA 1000,Fall 2024,3,A,KSU,completed,",
    outsideDegree,
    "csv",
  );
  expect(review(old, outsideDegree).attempt?.credits).toBe(3);
});

test.each(["", "??", "0.1", "-1", "1e2", "3x"])(
  "a missing or malformed amount %s cannot become an explicit zero",
  (credits) => {
    const [item] = importRows(
      template + "ENGR 3398,Fall 2026," + credits + ",V,KSU,completed,",
      courses,
      "csv",
    );
    const check = review({ ...item, unmatched: true }, courses);
    expect(check.errors.credits).toBeTruthy();
    expect(check.attempt).toBeUndefined();
  },
);

test("allow a posted zero for documented options in their own year and for audits", () => {
  expect(zeroOption("ENGR 3398", "Summer 2019")).toBeUndefined();
  expect(zeroOption("ENGR 3398", "Fall 2019")).toBe("only");
  expect(zeroOption("BUSA 3150", "Spring 2031")).toBe("only");
  expect(zeroOption("IS 3397", "Fall 2026")).toBe("optional");
  expect(zeroOption("BUSA 3150", "Fall 2016")).toBeUndefined();
  const base = {
    id: "a",
    credits: 0,
    grade: "A",
    course: "MATH 1113",
    term: "Fall 2026",
  };
  expect(attemptSchema.safeParse(base).success).toBe(false);
  expect(attemptSchema.safeParse({ ...base, grade: "V" }).success).toBe(true);
  expect(
    attemptSchema.safeParse({ ...base, course: "BUSA 3150" }).success,
  ).toBe(true);
});

test("a manual credit confirmation needs evidence and stays separate from acceptance", () => {
  const row = {
    ...draft(),
    course: "XTRA 1000",
    term: "Fall 2025",
    grade: "T",
    origin: "transfer",
    credits: "3",
    unmatched: true,
    credit_confirmed: true,
  };
  expect(review(row, courses).errors.evidence).toContain("credit");
  const checked = review(
    { ...row, evidence: "Synthetic transcript" },
    courses,
  ).attempt;
  expect(checked).toMatchObject({
    credit_confirmed: true,
    accepted: null,
    approved: false,
  });
});

test.each([2023, 2024, 2025, 2026])(
  "IS 3397 requires evidence of each separate three-credit award in %i",
  (year) => {
    const posted = {
      id: "study",
      course: "IS 3397",
      term: "Fall " + year,
      grade: "A",
      credits: 3,
      topic: "Project",
      repeatable: true,
      evidence: "150 hours confirmed",
    };
    const rule = repeatPolicy(posted.course, posted.term);
    expect(rule?.hours).toEqual([3]);
    expect(rule?.condition).toContain("150 field hours");
    expect(attemptSchema.safeParse(posted).success).toBe(true);
    for (const change of [
      { term: "Fall 2022" },
      { credits: 0 },
      { credits: 1 },
      { credits: 2 },
      { topic: "" },
      { evidence: "" },
    ])
      expect(attemptSchema.safeParse({ ...posted, ...change }).success).toBe(
        false,
      );
    expect(
      attemptSchema.safeParse({
        ...posted,
        repeatable: false,
        credits: 0,
        topic: "",
        evidence: "",
      }).success,
    ).toBe(true);
  },
);
