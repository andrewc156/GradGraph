import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { GpaView } from "./GpaView";
import { describe, expect, it } from "vitest";
import degree from "../../../fixtures/degree.json";
import {
  graduationGpa,
  postedRequest,
  scenarioRequest,
  withOverride,
} from "./gpaModel";
import type { Inputs } from "./planModel";
import { emptyProfile, profileSchema } from "./profile";
import { attemptSchema } from "./recordTypes";
import { settingsSchema } from "./settings";

const inputs: Inputs = {
  kind: "degree",
  record: profileSchema.parse(degree.record),
  settings: settingsSchema.parse(degree.settings),
  snapshot: null,
};
const pending = attemptSchema.parse({
  id: "pending",
  course: "CS 3502",
  grade: "IP",
  status: "in_progress",
  term: "Fall 2026",
  credits: 3,
});
const repeat = attemptSchema.parse({
  ...pending,
  id: "retake",
  course: "ENGL 1101",
  term: "Spring 2027",
  status: "planned",
  grade: "A",
});
const record = {
  ...inputs.record,
  attempts: [...inputs.record.attempts, pending, repeat],
};

describe("GPA requests", () => {
  it("includes duplicate credit decisions in both ledgers without sending unrelated approvals", () => {
    const paired = profileSchema.parse({
      ...record,
      approvals: [
        {
          kind: "duplicate",
          courses: ["AI3642", "CS3642"],
          status: "documented",
          evidence: "Decision on file",
        },
        { kind: "permission", courses: ["CS4491"], status: "pending" },
      ],
    });
    expect(postedRequest(paired).approvals).toEqual([paired.approvals[0]]);
    expect(
      scenarioRequest({ ...inputs, record: paired }, [], 3).approvals,
    ).toEqual([paired.approvals[0]]);
    expect(
      profileSchema.safeParse({
        ...paired,
        approvals: [...paired.approvals, paired.approvals[0]],
      }).success,
    ).toBe(false);
  });
  it.each(["W", "T", "NA", "U", "V", "K", "WF", "S"])(
    "retains a supplied %s when previewing a letter-grade scenario",
    (grade) => {
      const course = attemptSchema.parse({ ...pending, grade });
      const settings = withOverride(inputs.settings, course.course, "A");
      const scenario = scenarioRequest(
        {
          ...inputs,
          settings,
          record: { ...record, attempts: [course] },
        },
        [],
        3,
      );
      expect(scenario.projected[0].grade).toEqual(grade);
    },
  );
  it("retains the default for a later retake after the committed course fails", () => {
    const settings = withOverride(inputs.settings, "CS 3502", "F");
    const later = { ...pending, id: "new", term: "Spring 2027" };
    expect(
      scenarioRequest({ ...inputs, record, settings }, [later], 3).projected,
    ).toEqual([{ ...pending, grade: "F" }, repeat, { ...later, grade: "B" }]);
  });
  it("keeps the posted cutoff, pending repeat evidence and original grades separate from projections", () => {
    const settings = withOverride(inputs.settings, "ENGL 1101", "F");
    const scenario = scenarioRequest(
      { ...inputs, record, settings },
      [repeat],
      3.5,
    );
    expect(scenario).toEqual({
      year: inputs.record.year,
      approvals: inputs.record.approvals,
      attempts: inputs.record.attempts,
      as_of: "Fall 2026",
      projected: [
        { ...pending, grade: "B" },
        { ...repeat, grade: "F" },
      ],
      target: 3.5,
    });
    expect(postedRequest(record)).toEqual({
      approvals: [],
      year: inputs.record.year,
      attempts: [
        ...inputs.record.attempts,
        { ...pending, grade: "IP" },
        { ...repeat, grade: "A" },
      ],
      as_of: "Fall 2026",
    });
    expect(scenario.attempts[0]).toMatchObject({
      course: "ENGL 1101",
      grade: "B",
    });
  });

  it("uses the new default for solver placements, keeps record assumptions and sends each ID once", () => {
    const placement = {
      ...repeat,
      id: "gg.CS4850.3",
      course: "CS 4850",
      grade: inputs.settings.grade,
    };
    const settings = settingsSchema.parse({ ...inputs.settings, grade: "C" });
    const scenario = scenarioRequest(
      { ...inputs, record, settings },
      [
        { ...repeat, grade: "D" },
        placement,
        placement,
        inputs.record.attempts[0],
      ],
      null,
    );
    expect(scenario.projected).toEqual([
      { ...pending, grade: "C" },
      repeat,
      { ...placement, grade: "C" },
    ]);
    const ids = [...scenario.attempts, ...scenario.projected].map(
      (row) => row.id,
    );
    expect(new Set(ids).size).toBe(ids.length);
    expect(scenario.target).toBeNull();
  });

  it("can remove a failed course override without a plan and restore entered and default grades", () => {
    const low = withOverride(
      withOverride(inputs.settings, repeat.course, "D"),
      pending.course,
      "F",
    );
    const restored = withOverride(
      withOverride(low, repeat.course, null),
      pending.course,
      null,
    );
    expect(low.grades).toEqual({ "ENGL 1101": "D", "CS 3502": "F" });
    expect(restored).toEqual(inputs.settings);
    expect(
      scenarioRequest({ ...inputs, record, settings: restored }, [], 0)
        .projected,
    ).toEqual([{ ...pending, grade: "B" }, repeat]);
  });

  it("leaves a posted-only or empty record without a projection", () => {
    expect(scenarioRequest(inputs, [], 4)).toEqual({
      ...postedRequest(inputs.record),
      approvals: [],
      projected: [],
      target: 4,
    });
    expect(
      scenarioRequest({ ...inputs, record: emptyProfile }, [], null).projected,
    ).toEqual([]);
  });
});

describe("university graduation GPA", () => {
  const totals = { gpa: 2, hours: 3, display: "2.00", quality_points: 6 };
  const snapshot = {
    institutional: totals,
    cumulative: { gpa: 1.5, hours: 6, display: "1.50", quality_points: 9 },
    terms: {},
    ledger: [],
    ambiguities: [],
    earned_hours: 35,
    qualifying_hours: 29,
  };
  it("holds the university result when credit could change which GPA applies", () => {
    expect(
      graduationGpa({
        ...snapshot,
        qualifying_hours: 30,
        credit_review: {
          university: "Confirm the reported hours.",
          program: "",
        },
      }),
    ).toEqual({
      basis: "institutional",
      status: "Needs credit review",
      conflict: false,
    });
  });
  it("switches at 30 qualifying hours and flags different outcomes", () => {
    expect(graduationGpa(snapshot)).toEqual({
      basis: "cumulative",
      status: "Below 2.00",
      conflict: false,
    });
    expect(graduationGpa({ ...snapshot, qualifying_hours: 30 })).toEqual({
      basis: "institutional",
      status: "Meets 2.00",
      conflict: true,
    });
  });
  it("does not label zero GPA hours a failure", () => {
    const empty = { gpa: null, hours: 0, display: null, quality_points: 0 };
    expect(
      graduationGpa({ ...snapshot, cumulative: empty, institutional: empty })
        .status,
    ).toBe("No GPA");
  });
});

it("shows applied overrides for correction even when no plan or future attempts are available", () => {
  const settings = withOverride(inputs.settings, "CS 4850", "F");
  const html = renderToStaticMarkup(
    createElement(GpaView, {
      inputs: { ...inputs, settings },
      onChange: () => {},
    }),
  );
  expect(html).toContain("Default grade");
  expect(html).toContain("CS 4850 override");
  expect(html).toContain("No override");
  expect(html).toContain("Outside this preview");
});

it.each(["exam", "other"])(
  "keeps an unposted %s out of letter grade scenarios",
  (origin) => {
    const row = attemptSchema.parse({
      ...pending,
      origin,
      grade: null,
      accepted: true,
    });
    const settings = withOverride(inputs.settings, row.course, "A");
    const result = scenarioRequest(
      { ...inputs, settings, record: { ...record, attempts: [row] } },
      [],
      3,
    );
    expect(result.projected).toEqual([]);
    expect(result.attempts).toEqual([row]);
  },
);
