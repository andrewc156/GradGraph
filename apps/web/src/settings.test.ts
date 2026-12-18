import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { PlanControls } from "./PlanControls";
import { describe, expect, it } from "vitest";
import { planningTerms, settingsSchema } from "./settings";

const term = "Spring 2027";
const meeting = {
  first: "2027-01-04",
  last: "2027-01-11",
  days: [0],
  campus: "Marietta",
  start: 540,
  end: 720,
};
const job = {
  term,
  first: meeting.first,
  last: meeting.last,
  campus: meeting.campus,
  days: [0, 2, 4],
  earliest: 720,
  latest: 1020,
  min_minutes: 120,
  max_minutes: 240,
  target_minutes: 600,
  max_days: 3,
};

describe("plan settings", () => {
  it("supplies all default solve inputs", () => {
    expect(settingsSchema.parse({})).toEqual({
      start: term,
      terms: 12,
      cap: 18,
      summer_cap: 13,
      minimum: 0,
      summer: true,
      caps: {},
      standing: {},
      blocked: [],
      deadline: null,
      objective: "earliest",
      pins: {},
      excluded: [],
      forbidden: [],
      requested: [],
      requested_after: {},
      assume_offered: [],
      strict_terms: [],
      online_learner: false,
      waitlist: false,
      allow_unknown: true,
      grade: "B",
      grades: {},
      section_locks: {},
      fixed: [],
      flexible: [],
      travel: { between: 0, local: 0, hard: true },
      earliest_start: 0,
      hard_start: false,
      avoid_days: [],
      preferred_campus: null,
      preferred_delivery: null,
      avoid_summer: false,
      prefer_program: false,
      time_limit: 6,
      seed: 0,
    });
  });
  it("retains summers and skipped terms when computing the deadline", () => {
    const settings = settingsSchema.parse({
      start: "fall2027",
      terms: 4,
      summer: false,
      blocked: ["Spring 2028"],
      caps: { "Summer 2028": 0 },
      deadline: "Fall 2028",
      objective: "trips",
      pins: { cs3503: "Fall 2028" },
      section_locks: { "CS 3503": "a.01" },
    });
    expect(planningTerms(settings)).toEqual([
      "Fall 2027",
      "Spring 2028",
      "Summer 2028",
      "Fall 2028",
    ]);
    expect(settings.pins).toEqual({ "CS 3503": "Fall 2028" });
    expect(settingsSchema.safeParse({ ...settings, terms: 3 }).success).toBe(
      false,
    );
  });
  it.each([
    { terms: 0 },
    { terms: 22 },
    { terms: 2 ** 32 },
    { start: "Fall 2099", terms: 2 },
    { cap: 0 },
    { summer_cap: 31 },
    { minimum: 1.2 },
    { standing: { [term]: "graduated" } },
    { caps: { [term]: -1 } },
    { caps: { [term]: 31 } },
    { caps: { [term]: 2.5 } },
    { only_open: true },
    { travel: { limit: 0 } },
    { travel: { local: 121 } },
    { travel: { between: 301 } },
    { time_limit: 0 },
    { time_limit: 61 },
    { seed: 2147483648 },
    { hard_start: 1 },
    { earliest_start: 1441 },
    { avoid_days: [7] },
    { objective: "balanced" },
    { objective: "trips" },
    { objective: "fast" },
    { section_locks: { "CS 3503": "abc" } },
    { grades: { "CS 3503": "P" } },
    { requested: ["bad code"] },
    { requested_after: { "CS 3503": term } },
    { requested: Array(81).fill("CS 3503") },
    { preferred_delivery: "remote" },
    { preferred_campus: "Online" },
    { online_learner: "yes" },
  ])("rejects invalid input %j", (data) => {
    expect(settingsSchema.safeParse(data).success).toBe(false);
  });
  const outside = "Fall 2027";
  const placement = { course: "CS 3503", term: outside };
  it.each([
    { standing: { [outside]: "probation" } },
    { blocked: [outside] },
    { strict_terms: [outside] },
    { caps: { [outside]: 5 } },
    { pins: { "CS 3503": outside } },
    { deadline: outside },
    { assume_offered: [placement] },
    { forbidden: [placement] },
    { requested: ["CS 3503"], requested_after: { "CS 3503": outside } },
    { fixed: [{ term: outside, meeting }] },
    { flexible: [{ ...job, term: outside }] },
  ])("rejects shortening the horizon past %j", (data) => {
    const saved = settingsSchema.parse(data);
    expect(settingsSchema.safeParse({ ...saved, terms: 2 }).success).toBe(
      false,
    );
  });
});
describe("work patterns", () => {
  it("uses Monday as zero and keeps the last date active through midnight", () => {
    const settings = settingsSchema.parse({
      fixed: [
        {
          term,
          meeting: { ...meeting, exceptions: [meeting.first], end: 1440 },
        },
      ],
      flexible: [job],
    });
    expect(settings.fixed[0].label).toBe("Work");
    expect(settings.flexible[0]).toEqual({ ...job, exceptions: [], grid: 30 });
  });
  it.each([
    { days: [] },
    { days: [1, 1] },
    { days: [-1] },
    { days: [0], last: "2027-01-10", exceptions: [meeting.first] },
    { exceptions: ["2027-01-12"] },
    { days: [6], first: meeting.last },
    { first: "2026-12-31" },
    { first: "2027-02-29" },
    { last: "2027-12-30" },
    { last: "2027-01-03" },
    { end: 540 },
    { start: -1 },
    { other: 1 },
  ])("rejects invalid shifts %j", (data) => {
    expect(
      settingsSchema.safeParse({
        fixed: [{ term, meeting: { ...meeting, ...data } }],
      }).success,
    ).toBe(false);
  });
  it.each([
    { grid: 10 },
    { target_minutes: 610 },
    { min_minutes: 241 },
    { max_days: 0 },
    { max_days: 8 },
    { campus: "Other" },
    { latest: 720 },
    { days: [7] },
    { exceptions: ["2027-02-01"] },
  ])("rejects invalid flexible work %j", (data) => {
    expect(
      settingsSchema.safeParse({ flexible: [{ ...job, ...data }] }).success,
    ).toBe(false);
  });
  it("permits one flexible job per term", () => {
    expect(settingsSchema.safeParse({ flexible: [job, job] }).success).toBe(
      false,
    );
    expect(
      settingsSchema.safeParse({
        flexible: [job, { ...job, term: "Summer 2027" }],
      }).success,
    ).toBe(true);
  });
});

it("shows saved work, course choices and blocked pins in the editor", () => {
  const settings = settingsSchema.parse({
    fixed: [
      {
        term,
        label: "Library",
        meeting: { ...meeting, exceptions: [meeting.first] },
      },
    ],
    flexible: [job],
    blocked: [term],
    pins: { "CS 3503": term },
    assume_offered: [{ course: "CS 4300", term: "Fall 2027" }],
    requested: ["MATH 2202"],
    requested_after: { "MATH 2202": term },
    forbidden: [{ course: "CS 4850", term }],
    excluded: ["CSE 1321L"],
  });
  const html = renderToStaticMarkup(
    createElement(PlanControls, { settings, courses: {}, onChange: () => {} }),
  );
  expect(html).toContain("CS 3503 is pinned to Spring 2027");
  expect(html).toContain("Library");
  expect(html).toContain("Days off · 2027-01-04");
  expect(html).toContain("Marietta · Mon, Wed, Fri");
  expect(html).toContain("Flexible · 600 min/week");
  expect(html).toContain("09:00 to 12:00");
  expect(html).toContain("Assume CS 4300 · Fall 2027");
  expect(html).toContain("Request MATH 2202 after Spring 2027");
  expect(html).toContain("Forbid CS 4850 in Spring 2027");
  expect(html).toContain("Exclude CSE 1321L");
});
