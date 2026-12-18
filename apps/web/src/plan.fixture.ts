import type { Placement, Plan } from "./planModel";
import type { Schema } from "./profile";

export const term = "Spring 2027";
export const meeting: Schema["Meeting"] = {
  first: "2027-03-01",
  last: "2027-03-22",
  days: [0],
  start: 540,
  end: 615,
  campus: "Marietta",
  exceptions: ["2027-03-08"],
};
export const section: Schema["Section"] = {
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
export const week: Schema["Week"] = {
  term,
  sections: [section],
  fixed: [],
  shifts: [],
  campus_days: 1,
  changes: 0,
  gaps: 0,
  travel_shortfall: 0,
};
export const placement: Placement = {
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
    credit_confirmed: false,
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

export const singleCourse: Plan = {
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
  assignments: [placement],
  weeks: [week],
};
