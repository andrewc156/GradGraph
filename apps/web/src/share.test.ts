import Papa from "papaparse";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Advising } from "./Advising";
import { type Placement, type Plan } from "./planModel";
import { emptyProfile, type Schema } from "./profile";
import { settingsSchema } from "./settings";
import { assignmentsCsv, calendarEvents, calendarIcs } from "./share";

const term = "Spring 2027";
const meeting: Schema["Meeting"] = {
  first: "2027-03-01",
  last: "2027-03-22",
  days: [0],
  start: 540,
  end: 615,
  campus: "Marietta",
  exceptions: ["2027-03-08"],
};
const section: Schema["Section"] = {
  course: "CS 3305",
  term,
  crn: "SYN-01",
  status: "open",
  delivery: "in_person",
  arranged: false,
  part_of_term: "",
  permission: false,
  topic: "private topic",
  meetings: [meeting],
};
const week: Schema["Week"] = {
  term,
  sections: [section],
  fixed: [],
  shifts: [],
  campus_days: 1,
  changes: 0,
  gaps: 0,
  travel_shortfall: 0,
};
const settings = settingsSchema.parse({});
const placement: Placement = {
  attempt: {
    id: "private-id",
    course: section.course,
    term,
    credits: 3,
    status: "planned",
    origin: "KSU",
    grade: "WF",
    evidence: "private evidence",
    topic: "private topic",
    original_course: "",
    approved: false,
    repeatable: false,
    renewal: false,
  },
  title: 'Séminaire, "graphs"',
  requirements: ["major"],
  reason: "private reason",
  offering: {
    state: "scheduled",
    complete: false,
    source: "private import",
    snapshot_date: "2026-12-17",
    detail: "private detail",
  },
  enrollment: {
    course: section.course,
    term,
    rule_id: "cs",
    qualified: true,
    coverage: "current",
    advising_caution: false,
    condition: "private condition",
    unmet: [],
    used: [],
    notes: ["private note"],
    source: null,
  },
  crn: section.crn,
  warnings: ["private warning"],
};

describe("term CSV", () => {
  it("exports UTF-8 assignments with quoted fields and no record details", () => {
    const text = assignmentsCsv({ assignments: [placement], weeks: [week] });
    expect(text.startsWith("\uFEFF")).toBe(true);
    expect(text).not.toMatch(/private|grade|WF|GPA/i);
    expect(
      Papa.parse(text, { header: true, skipEmptyLines: true }).data,
    ).toEqual([
      {
        term,
        course: "CS 3305",
        title: 'Séminaire, "graphs"',
        credits: "3",
        requirements: "major",
        crn: "SYN-01",
        offering: "scheduled",
        snapshot: "2026-12-17",
        seats: "open",
        timing: "Timed",
      },
    ]);
  });

  it.each([
    "=1+2",
    "+1",
    "-42",
    "@SUM(1)",
    "\t1",
    "\r1",
    "\n1",
    "  \u200b＝2",
    ' =SUM(1,2)\r\n"extra"',
  ])("neutralizes %j even with whitespace or embedded newlines", (value) => {
    const text = assignmentsCsv({
      assignments: [
        { ...placement, title: value, crn: value, requirements: [value] },
      ],
    });
    expect(
      Papa.parse(text, { header: true, skipEmptyLines: true }).data,
    ).toMatchObject([
      { title: "'" + value, crn: "'" + value, requirements: "'" + value },
    ]);
  });
});

function calendar(schedule: Schema["Week"], includeWork = false) {
  return calendarIcs(
    calendarEvents([schedule], settings.travel, includeWork).events,
  );
}

it("identifies demonstration data in both downloads", () => {
  const csv = assignmentsCsv({ assignments: [placement], weeks: [week] }, true);
  expect(csv).toContain("scheduled (synthetic)");
  const { events } = calendarEvents([week], settings.travel);
  expect(calendarIcs(events, true)).toContain("SUMMARY:Demo · CS 3305");
});

describe("calendar", () => {
  it("keeps Eastern clocks, uses inclusive dates and omits the break", () => {
    const text = calendar(week);
    expect(text).toContain("X-WR-TIMEZONE:America/New_York");
    expect(text.match(/^DTSTART:.+/gm)).toEqual([
      "DTSTART:20270301T140000Z",
      "DTSTART:20270315T130000Z",
      "DTSTART:20270322T130000Z",
    ]);
    expect(text).toContain("DTEND:20270315T141500Z");
    expect(text).toContain("LOCATION:Marietta");
    expect(text).not.toMatch(/private|20270308/);
    expect(text.endsWith("END:VCALENDAR\r\n")).toBe(true);
  });

  it("skips incomplete sections and optional work, keeps generic shifts across fall DST and midnight", () => {
    const sunday = {
      ...meeting,
      first: "2027-10-31",
      last: "2027-11-07",
      exceptions: [],
      days: [6],
      start: 1380,
      end: 1440,
    };
    const schedule: Schema["Week"] = {
      ...week,
      term: "Fall 2027",
      sections: [
        { ...section, delivery: "asynchronous", meetings: [] },
        { ...section, arranged: true },
        { ...section, meetings: [{ ...meeting, campus: "TBA" }] },
        { ...section, delivery: "online" },
      ],
      fixed: [
        { term: "Fall 2027", label: "private employer", meeting: sunday },
      ],
      shifts: [{ ...sunday, start: 720, end: 810 }],
    };
    expect(calendar(schedule)).not.toContain("BEGIN:VEVENT");
    const text = calendar(schedule, true);
    expect(text.match(/^SUMMARY:.+/gm)).toEqual([
      "SUMMARY:Proposed shift",
      "SUMMARY:Work",
      "SUMMARY:Proposed shift",
      "SUMMARY:Work",
    ]);
    expect(text).toContain("DTEND:20271101T040000Z");
    expect(text).toContain("DTEND:20271108T050000Z");
    expect(text).not.toMatch(/private|LOCATION|3305/);
  });

  it("reports nonexistent New York times instead of moving the meeting", () => {
    const gap = {
      ...meeting,
      first: "2027-03-14",
      last: "2027-03-14",
      days: [6],
      exceptions: [],
      start: 150,
      end: 210,
    };
    expect(
      calendarEvents(
        [{ ...week, sections: [{ ...section, meetings: [gap] }] }],
        settings.travel,
      ),
    ).toEqual({ events: [], skipped: 1 });
  });

  it("keeps IDs stable when work is added and distinct for each meeting", () => {
    const schedule = {
      ...week,
      sections: [
        {
          ...section,
          meetings: [meeting, { ...meeting, start: 720, end: 780 }],
        },
      ],
      fixed: [
        {
          term,
          label: "private",
          meeting: { ...meeting, start: 420, end: 480 },
        },
      ],
    };
    const ids = calendar(schedule).match(/^UID:.+/gm) ?? [];
    expect(new Set(ids).size).toBe(6);
    expect(calendar(schedule, true).match(/^UID:.+/gm)).toEqual(
      expect.arrayContaining(ids),
    );
  });

  it("escapes injected properties and folds at UTF-8 character boundaries", () => {
    const course =
      "CS,lab;\\room\r\nEND:VEVENT\nBEGIN:VEVENT" + "📚".repeat(40);
    const text = calendar({ ...week, sections: [{ ...section, course }] });
    expect(text.match(/^BEGIN:VEVENT/gm)).toHaveLength(3);
    expect(text).not.toMatch(/(?<!\r)\n|\r(?!\n)/);
    for (const line of text.split("\r\n")) {
      expect(new TextEncoder().encode(line).length).toBeLessThanOrEqual(75);
    }
    expect(text.replaceAll("\r\n ", "")).toContain(
      "SUMMARY:CS\\,lab\\;\\\\room\\nEND:VEVENT\\nBEGIN:VEVENT" +
        "📚".repeat(40),
    );
  });
});

it("prints timing, checked decisions, questions and dates without private details", () => {
  const degree: Schema["Edition"] = {
    version: "demo",
    year: emptyProfile.year,
    program: "Computer Science, B.S.",
    institution: "Kennesaw State University",
    level: "Undergraduate",
    framework: "core_impacts",
    rules: [],
    pathways: {},
    courses: {},
    exclusions: [],
    notes: [],
    coverage: {},
    progression: [],
    recommendations: [],
    cumulative_minimum: true,
    sources: [
      {
        source_id: "degree.2026-2027",
        edition: emptyProfile.year,
        url: "https://catalog.kennesaw.edu/",
        locator: "",
        retrieved_at: "2026-10-12T12:00:00Z",
        content_hash: null,
        effective_from: "",
        effective_until: "",
        review_state: "checked",
        format: "",
        finding: "",
      },
    ],
  };
  const plan: Plan = {
    status: "optimal",
    validated: true,
    label: "Earliest under these assumptions",
    solve_seconds: 1,
    version: {
      degree: "",
      registration: "",
      forecast: "",
      sections: null,
      policies: "",
      solver: "",
      seed: 0,
      time_limit: 1,
    },
    finish: term,
    weeks: [{ ...week, sections: [{ ...section, arranged: true }] }],
    assignments: [placement],
    checks: [
      {
        id: "program_gpa",
        title: "Cumulative GPA",
        state: "unmet",
        detail: "private 1.75",
        source: "",
      },
    ],
    assumptions: ["private assumption"],
  };
  const props = {
    plan,
    degree,
    inputs: {
      kind: "degree" as const,
      settings,
      record: {
        ...emptyProfile,
        approvals: [
          {
            kind: "degree" as const,
            courses: ["CS 1234"],
            substitutes_for: ["CS 2345"],
            status: "pending" as const,
            rule: "",
            topic: "",
            evidence: "private letter",
            start: null,
            until: null,
            credits: null,
          },
        ],
      },
      snapshot: {
        synthetic: true,
        source: "private source",
        snapshot_date: "2026-12-17",
      },
    },
  };
  const decision = "Moving CS 3305 delays graduation by one term.";
  expect(renderToStaticMarkup(createElement(Advising, props))).not.toContain(
    decision,
  );
  const text = renderToStaticMarkup(
    createElement(Advising, { ...props, decisions: [decision] }),
  );
  for (const value of [
    term,
    "Time or location TBA",
    decision,
    "CS 1234 in place of CS 2345",
    "2026-10-12",
    "2026-12-17",
    "Synthetic sections",
    "independent planner",
  ]) {
    expect(text).toContain(value);
  }
  expect(text).not.toMatch(/private|WF|GPA|1\.75|grade/i);
});
