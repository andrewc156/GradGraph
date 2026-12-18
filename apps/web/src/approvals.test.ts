import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { Approvals } from "./ApprovalEditor";
import { approvalSchema, readApproval } from "./approvals";
import { attemptSchema } from "./recordTypes";
import type { Schema } from "./profile";

function submit(fields: Record<string, string>) {
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) form.set(name, value);
  return readApproval(form);
}

it("keeps the scope and course order of a documented substitution", () => {
  expect(
    submit({
      kind: "degree",
      courses: "cs1301",
      substitutes_for: "cse1321, cse1321l",
      status: "documented",
      evidence: " Chair decision ",
      start: "fall2026",
      until: "Spring 2027",
      credits: "4",
    }).data,
  ).toEqual({
    kind: "degree",
    courses: ["CS 1301"],
    substitutes_for: ["CSE 1321", "CSE 1321L"],
    status: "documented",
    evidence: "Chair decision",
    start: "Fall 2026",
    until: "Spring 2027",
    rule: "",
    topic: "",
    credits: 4,
  });
});

it("keeps a progression exception local to the catalog that granted it", () => {
  const fields = {
    kind: "progression",
    courses: "CSE 1322",
    rule: "field.CSE1322",
  };
  expect(
    submit({ ...fields, catalog_year: "2025-2026" }).data?.catalog_year,
  ).toBe("2025-2026");
  expect(submit({ ...fields, catalog_year: "" }).data?.catalog_year).toBeNull();
  expect(submit({ ...fields, catalog_year: "2025-2027" }).success).toBe(false);
  expect(
    submit({ ...fields, catalog_year: "2025-2026", kind: "permission" })
      .success,
  ).toBe(false);
  expect(submit({ ...fields, topic: "Robotics" }).success).toBe(false);
});

it("normalizes the target course without changing a registration rule ID", () => {
  const fields = {
    kind: "prerequisite",
    courses: "cs1301",
    substitutes_for: "cse1321",
  };
  const rule = "registration.2026-27.CS4504";
  expect(submit({ ...fields, rule: "cs4504" }).data?.rule).toBe("CS 4504");
  expect(submit({ ...fields, rule }).data?.rule).toBe(rule);
});

it("keeps section-only permission tied to a single course and term", () => {
  const fields = {
    kind: "permission",
    courses: "CS4850",
    crn: "SYN-01",
    start: "Spring 2027",
  };
  expect(submit(fields).data).toMatchObject({
    crn: "SYN-01",
    courses: ["CS 4850"],
    start: "Spring 2027",
    until: "Spring 2027",
  });
  expect(submit({ ...fields, start: "" }).success).toBe(false);
  expect(submit({ ...fields, until: "Fall 2027" }).success).toBe(false);
  expect(submit({ ...fields, courses: "CS 4850,CS 3502" }).success).toBe(false);
  expect(submit({ ...fields, crn: "", start: "" }).success).toBe(true);
});

it("uses one term for an overload and defaults to pending", () => {
  expect(
    submit({ kind: "overload", start: "Summer 2027", credits: "15" }).data,
  ).toMatchObject({
    start: "Summer 2027",
    until: "Summer 2027",
    credits: 15,
    status: "pending",
  });
});

it.each([
  {
    kind: "overload",
    credits: 21,
    start: "Fall 2027",
    until: "Fall 2027",
    courses: ["CS 4850"],
  },
  { kind: "waiver", rule: "major.CS4850", credits: 1 },
  { kind: "waiver", rule: "major.CS4850", topic: "AI" },
  { kind: "permission", courses: ["CS 3502"], substitutes_for: ["CS 4850"] },
  { kind: "pairing", courses: ["CSE 1321"], credits: 1 },
  { kind: "repeat", courses: ["CS 3502"], rule: "major.CS3502" },
  { kind: "repeat", courses: ["CS 3502"], crn: "1" },
  { kind: "degree", courses: ["CS 1301"] },
  { kind: "prerequisite", substitutes_for: ["CS 3305"] },
  {
    kind: "permission",
    courses: ["CS 4491"],
    status: "documented",
    evidence: " ",
  },
  {
    kind: "repeat",
    courses: ["CS 3305"],
    start: "Fall 2027",
    until: "Summer 2027",
  },
  { kind: "duplicate", courses: ["CS3642"] },
  { kind: "duplicate", courses: ["CS3642", "CS 3642"] },
  { kind: "duplicate", courses: ["AI3642", "CS3642"], until: "Fall 2026" },
  { kind: "duplicate", courses: ["AI3642", "CS3642"], rule: "electives.abc" },
  { kind: "pairing" },
  { kind: "progression", courses: ["CSE 1321", "cse1321"] },
  { kind: "waiver", rule: " " },
  { kind: "waiver", rule: "minimum.major.CS4850" },
  { kind: "waiver", rule: "minimum.total" },
  { kind: "topic", rule: "electives.ai", courses: ["CS 4491"] },
  { kind: "topic", rule: "", topic: "Vision", courses: ["CS 4491"] },
  {
    kind: "topic",
    rule: "electives.ai",
    topic: "Vision",
    courses: ["CS 4491", "CSE 4983"],
  },
  { kind: "overload", start: "Fall 2026", until: "Spring 2027", credits: 20 },
])("rejects incomplete or conflicting $kind scope", (value) => {
  expect(approvalSchema.safeParse(value).success).toBe(false);
});

it("shows saved decisions and only offers pins for this pathway and direct credit", () => {
  const degree: Schema["Edition"] = JSON.parse(
    readFileSync(
      new URL("../../../data/catalogs/2026-2027/degree.json", import.meta.url),
      "utf8",
    ),
  );
  const html = renderToStaticMarkup(
    createElement(Approvals, {
      attempts: [
        attemptSchema.parse({
          id: "a1",
          course: "MATH 1113",
          credits: 3,
          term: "Fall 2026",
          grade: "A",
        }),
      ],
      approvals: [
        approvalSchema.parse({
          kind: "waiver",
          status: "hypothetical",
          rule: "core.us",
        }),
      ],
      pins: { a1: "core.math", old: "electives.data" },
      degree,
      branch: "ai",
      onChange: () => {},
    }),
  );
  expect(html).toContain("Requirement waiver · Hypothetical");
  expect(html).toContain("Unpin MATH 1113");
  expect(html).toContain("Unavailable requirement · electives.data");
  expect(html).toContain('value="core.math"');
  expect(html).toContain('value="electives.AI3642"');
  expect(html).not.toContain('value="electives.data"');
  expect(html).not.toContain('value="carry.applied"');
});

it("limits a documented GPA basis to a single course whose department can specify it", () => {
  const fields = {
    kind: "permission",
    status: "documented",
    evidence: "Synthetic departmental decision",
    courses: "CSE4983",
    gpa_basis: "institutional",
  };
  expect(submit(fields).data?.gpa_basis).toBe("institutional");
  expect(
    submit({ ...fields, courses: "CS 4493", gpa_basis: "cumulative" }).success,
  ).toBe(true);
  expect(submit({ ...fields, courses: "CS 4400", gpa_basis: "" }).success).toBe(
    true,
  );
  const invalid: Record<string, string>[] = [
    { courses: "CS 4400" },
    { courses: "CSE 4983, CS 4493" },
    { crn: "123", start: "Spring 2027" },
    { kind: "repeat" },
    { gpa_basis: "major" },
  ];
  for (const changes of invalid) {
    expect(submit({ ...fields, ...changes }).success).toBe(false);
  }
});
