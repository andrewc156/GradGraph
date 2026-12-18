import { describe, expect, it } from "vitest";
import degree from "../../../fixtures/degree.json";
import type { Schema } from "./profile";
import { settingsSchema } from "./settings";
import {
  calendarWeeks,
  lockSection,
  releaseSection,
  timingKnown,
} from "./weekModel";

const settings = settingsSchema.parse(degree.settings);
const [job] = settings.fixed;
const section: Schema["Section"] = {
  course: "CS 3305",
  term: job.term,
  crn: "SYN-01",
  delivery: "in_person",
  status: "open",
  topic: "",
  permission: false,
  arranged: false,
  part_of_term: "",
  meetings: [{ ...job.meeting, days: [0, 2], start: 540, end: 615 }],
};
const week: Schema["Week"] = {
  term: job.term,
  sections: [section],
  fixed: [job],
  shifts: [],
  campus_days: 4,
  changes: 0,
  gaps: 0,
  travel_shortfall: 0,
};
const travel = { between: 45, local: 10, hard: false };

describe("dated weeks", () => {
  it("keeps the empty break week and the last Monday across daylight saving time", () => {
    const weeks = calendarWeeks(week, travel);
    expect(weeks[0].days.map((d) => d.blocks.map((b) => b.label))).toEqual([
      ["CS 3305"],
      ["Marietta job"],
      ["CS 3305"],
      ["Marietta job"],
      [],
      [],
      [],
    ]);
    expect(weeks[8].monday).toBe("2027-03-08");
    expect(weeks[8].days.flatMap((d) => d.blocks)).toEqual([]);
    expect(weeks[9].days[0].blocks[0].meeting.start).toBe(540);
    expect(weeks.at(-1)?.monday).toBe("2027-05-03");
    expect(
      weeks.at(-1)?.days.flatMap((d) => d.blocks.map((b) => b.label)),
    ).toEqual(["CS 3305"]);
  });

  it("counts only uninterrupted travel on dates shared by the class, online meeting and proposed shift", () => {
    const monday = {
      ...job.meeting,
      days: [0],
      first: "2027-01-18",
      last: "2027-01-25",
      exceptions: [],
    };
    const weeks = calendarWeeks(
      {
        ...week,
        fixed: [],
        sections: [
          {
            ...section,
            delivery: "hybrid",
            meetings: [
              {
                ...monday,
                campus: "Online",
                start: 635,
                end: 695,
                exceptions: ["2027-01-25"],
              },
              ...(section.meetings ?? []),
            ],
          },
        ],
        shifts: [{ ...monday, campus: "Kennesaw" }],
      },
      travel,
    );
    expect(weeks[0].changes).toBe(0);
    expect(weeks[1]).toMatchObject({ changes: 1, gaps: 45, shortfall: 20 });
    expect(weeks[1].days[0].transitions).toEqual([
      {
        from: "Marietta",
        to: "Kennesaw",
        start: 695,
        end: 720,
        required: 45,
        shortfall: 20,
      },
    ]);
    expect(weeks[1].days[0].blocks.map((b) => b.kind)).toEqual([
      "class",
      "class",
      "shift",
    ]);
    expect(weeks[2]).toMatchObject({ changes: 1, gaps: 105, shortfall: 0 });
    expect(weeks[3].changes).toBe(0);
  });

  it("includes a Sunday job ending at midnight and checks back-to-back local transitions", () => {
    const sunday = {
      ...job.meeting,
      days: [6],
      first: "2027-01-17",
      last: "2027-01-17",
      exceptions: [],
    };
    const [result] = calendarWeeks(
      {
        ...week,
        sections: [],
        fixed: [{ ...job, meeting: sunday }],
        shifts: [{ ...sunday, start: sunday.end, end: 1440 }],
      },
      travel,
    );
    expect(result).toMatchObject({
      monday: "2027-01-11",
      gaps: 0,
      changes: 0,
      shortfall: 10,
    });
    expect(result.days[6].transitions[0]).toMatchObject({
      start: 1020,
      end: 1020,
      required: 10,
    });
    expect(result.days[6].blocks[1].meeting.end).toBe(1440);
  });

  it("does not invent meeting dates for async or TBA sections", () => {
    const asyncSection: Schema["Section"] = {
      ...section,
      delivery: "asynchronous",
      meetings: [],
    };
    const tba = { ...section, meetings: [] };
    expect(
      calendarWeeks(
        { ...week, fixed: [], sections: [asyncSection, tba] },
        travel,
      ),
    ).toEqual([]);
    expect(timingKnown(asyncSection)).toBe(true);
    expect(timingKnown(tba)).toBe(false);
    expect(timingKnown({ ...section, arranged: true })).toBe(false);
    expect(timingKnown({ ...section, delivery: "online" })).toBe(false);
    expect(
      timingKnown({
        ...section,
        meetings: [{ ...job.meeting, campus: "TBA" }],
      }),
    ).toBe(false);
    expect(timingKnown(section)).toBe(true);
  });
});

it("pins the section term, changes the CRN and releases only that lock", () => {
  const initial = settingsSchema.parse({
    pins: { "CS 3503": "Fall 2027" },
    section_locks: { "CS 3503": "other" },
  });
  const locked = lockSection(initial, section);
  const changed = lockSection(locked, { ...section, crn: "SYN-02" });
  const released = releaseSection(changed, section.course);
  expect(initial.pins).toEqual({ "CS 3503": "Fall 2027" });
  expect(locked.section_locks).toEqual({
    "CS 3503": "other",
    "CS 3305": "SYN-01",
  });
  expect(changed.section_locks["CS 3305"]).toBe("SYN-02");
  expect(settingsSchema.parse(released)).toEqual({
    ...initial,
    pins: { ...initial.pins, "CS 3305": "Spring 2027" },
  });
});

it("shows commitments from a bordering term once and checks the actual commute", () => {
  const summer = {
    ...week,
    term: "Summer 2027",
    sections: [],
    fixed: [],
    shifts: [
      {
        ...job.meeting,
        campus: "Kennesaw" as const,
        days: [0],
        first: "2027-05-03",
        last: "2027-06-07",
        exceptions: [],
        start: 625,
        end: 685,
      },
    ],
  };
  const horizon = [week, summer];
  const fromSpring = calendarWeeks(week, travel, horizon);
  const fromSummer = calendarWeeks(summer, travel, horizon);
  for (const shared of [fromSpring.at(-1), fromSummer[0]]) {
    expect(shared).toMatchObject({
      monday: "2027-05-03",
      gaps: 10,
      shortfall: 35,
      changes: 1,
    });
    expect(shared?.days[0].blocks).toHaveLength(2);
  }
  expect(fromSpring.at(-1)?.days[0].blocks[1].label).toContain("Summer 2027");
  expect(fromSummer[0].days[0].blocks[0].label).toContain("Spring 2027");
  expect(calendarWeeks(week, travel).at(-1)?.days[0].blocks).toHaveLength(1);
});
