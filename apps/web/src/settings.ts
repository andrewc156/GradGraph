import { z } from "zod";
import { seasons } from "./timeline";
import { attemptSchema } from "./recordTypes";

const { term, course, id } = attemptSchema.shape;
const letter = z.enum(["A", "B", "C", "D", "F"]);
const weekday = z.int().min(0).max(6);
const minute = z.int().min(0).max(1440);
const date = z.iso.date().refine((value) => !value.startsWith("0000"));
const campus = z.enum(["Kennesaw", "Marietta", "Online"]);
const recurrence = {
  first: date,
  last: date,
  days: z.array(weekday).min(1, "Choose at least one work day.").max(7),
  exceptions: z.array(date).max(180).default([]),
};

const fixed = z.strictObject({
  term,
  label: z.string().trim().min(1).max(48).default("Work"),
  meeting: z.strictObject({
    ...recurrence,
    campus: campus.or(z.enum(["Other", "TBA"])),
    start: minute,
    end: minute,
  }),
});
const flexible = z.strictObject({
  ...recurrence,
  term,
  campus,
  earliest: minute,
  latest: minute,
  target_minutes: z.int().min(1).max(10080),
  min_minutes: z.int().min(15).max(1440),
  max_minutes: z.int().min(15).max(1440),
  max_days: z.int().min(1).max(7),
  grid: z.literal([15, 20, 30, 60]).default(30),
});
const travel = z.strictObject({
  between: z.int().min(0).max(300).default(0),
  local: z.int().min(0).max(120).default(0),
  hard: z.boolean().default(true),
});
const courseTerms = z.array(z.strictObject({ course, term })).max(200);
const cap = z.int().min(1).max(30);

function limitedRecord<V extends z.ZodType>(
  key: typeof course | typeof term,
  value: V,
  max: number,
) {
  return z
    .record(key, value)
    .refine(
      (obj) => Object.keys(obj).length <= max,
      `Use at most ${max} entries.`,
    );
}
export const standingSchema = z.enum([
  "good",
  "warning",
  "probation",
  "dismissed",
]);
export const standingNames = {
  good: "Good standing",
  warning: "Academic warning",
  probation: "Academic probation",
  dismissed: "Dismissed",
} satisfies Record<z.infer<typeof standingSchema>, string>;
const fields = z.strictObject({
  start: term.default("Spring 2027"),
  terms: z.int().min(1).max(21, { abort: true }).default(12),
  cap: cap.default(18),
  summer_cap: cap.default(13),
  minimum: z.int().min(0).max(30).default(0),
  summer: z.boolean().default(true),
  caps: limitedRecord(term, z.int().min(0).max(30), 21).default({}),
  standing: limitedRecord(term, standingSchema, 21).default({}),
  blocked: z.array(term).max(21).default([]),
  deadline: term.nullable().default(null),
  objective: z.enum(["earliest", "balanced", "trips"]).default("earliest"),
  pins: limitedRecord(course, term, 80).default({}),
  excluded: z.array(course).max(200).default([]),
  forbidden: courseTerms.default([]),
  requested: z.array(course).max(80).default([]),
  requested_after: limitedRecord(course, term, 80).default({}),
  assume_offered: courseTerms.default([]),
  strict_terms: z.array(term).max(21).default([]),
  online_learner: z.boolean().default(false),
  waitlist: z.boolean().default(false),
  allow_unknown: z.boolean().default(true),
  grade: letter.default("B"),
  grades: limitedRecord(course, letter, 100).default({}),
  section_locks: limitedRecord(course, id, 100).default({}),
  fixed: z.array(fixed).max(60).default([]),
  flexible: z.array(flexible).max(21).default([]),
  travel: travel.prefault({}),
  earliest_start: minute.default(0),
  hard_start: z.boolean().default(false),
  avoid_days: z.array(weekday).max(7).default([]),
  preferred_campus: z.enum(["Kennesaw", "Marietta"]).nullable().default(null),
  preferred_delivery: z
    .enum([
      "in_person",
      "hybrid",
      "synchronous",
      "asynchronous",
      "online",
      "unknown",
    ])
    .nullable()
    .default(null),
  avoid_summer: z.boolean().default(false),
  prefer_program: z.boolean().default(false),
  time_limit: z
    .number()
    .min(0.001)
    .max(60)
    .default(import.meta.env.MODE === "pages" ? 20 : 6),
  seed: z.int().min(0).max(2147483647).default(0),
});
export type Settings = z.infer<typeof fields>;

export function planningTerms({
  start,
  terms,
}: Pick<Settings, "start" | "terms">): string[] {
  const [season, year] = start.split(" ");
  const offset = seasons.indexOf(season);
  return Array.from({ length: terms }, (_, i) => {
    const index = offset + i;
    return seasons[index % 3] + " " + (Number(year) + Math.floor(index / 3));
  });
}

function workIssue(
  job: Settings["fixed"][number] | Settings["flexible"][number],
) {
  const pattern = "meeting" in job ? job.meeting : job;
  const { days, first, last, exceptions } = pattern;
  if (first.slice(0, 4) !== job.term.slice(-4))
    return "Start work in the year of the chosen term.";
  const day = 86400000;
  const start = Date.parse(first);
  const end = Date.parse(last);
  if (end < start || end - start > 200 * day)
    return "End work on or within 200 days after the first date.";
  if (new Set(days).size !== days.length)
    return "Choose each weekday only once.";
  if (exceptions.some((d) => d < first || d > last))
    return "Keep days off within the work dates.";
  let active = false;
  for (let time = start; time <= end; time += day) {
    const current = new Date(time);
    if (
      days.includes((current.getUTCDay() + 6) % 7) &&
      !exceptions.includes(current.toISOString().slice(0, 10))
    ) {
      active = true;
      break;
    }
  }
  if (!active)
    return "No selected work days fall in these dates after days off.";
  if ("meeting" in job) {
    if (job.meeting.start >= job.meeting.end)
      return "End the shift after it starts on the same day.";
  } else {
    if (job.earliest >= job.latest)
      return "Choose a latest end after the earliest start.";
    if (job.min_minutes > job.max_minutes)
      return "Keep the minimum shift at or below the maximum.";
    if (job.target_minutes % job.grid)
      return `Use a weekly target in multiples of ${job.grid} minutes.`;
  }
}

export const settingsSchema = fields.superRefine((value, ctx) => {
  function issue(field: keyof Settings, message: string) {
    ctx.addIssue({ code: "custom", path: [field], message });
  }
  if (value.objective !== "earliest" && !value.deadline)
    issue(
      "deadline",
      "Balanced and Fewer trips need a deadline. Choose Earliest finish to clear it.",
    );
  const calendar = planningTerms(value);
  if (Number(calendar.at(-1)?.split(" ")[1]) >= 2100)
    issue("terms", "End the planning horizon before 2100.");
  function check(field: keyof Settings, label: string, terms: string[]) {
    const missing = terms.find((t) => !calendar.includes(t));
    if (missing)
      issue(
        field,
        `Keep ${missing} in the horizon or change its ${label} first.`,
      );
  }
  if (value.deadline) check("deadline", "deadline", [value.deadline]);
  check("caps", "credit limit", Object.keys(value.caps));
  check("standing", "academic standing", Object.keys(value.standing));
  check("blocked", "skip setting", value.blocked);
  check("strict_terms", "verified section setting", value.strict_terms);
  check("pins", "course pin", Object.values(value.pins));
  check(
    "requested_after",
    "course delay",
    Object.values(value.requested_after),
  );
  for (const code of Object.keys(value.requested_after)) {
    if (!value.requested.includes(code))
      issue("requested_after", `Request ${code} to keep its delay condition.`);
  }
  check(
    "assume_offered",
    "assumed offering",
    value.assume_offered.map((x) => x.term),
  );
  check(
    "forbidden",
    "course restriction",
    value.forbidden.map((x) => x.term),
  );
  for (const key of ["fixed", "flexible"] as const) {
    check(
      key,
      "work schedule",
      value[key].map((x) => x.term),
    );
    for (const job of value[key]) {
      const message = workIssue(job);
      if (message) issue(key, message);
    }
  }
  if (
    new Set(value.flexible.map((job) => job.term)).size !==
    value.flexible.length
  )
    issue(
      "flexible",
      "Edit the existing flexible job or choose another term. Each term allows one flexible job.",
    );
  for (const code of Object.keys(value.section_locks)) {
    if (!value.pins[code])
      issue("section_locks", `Pin ${code} to a term to keep its section lock.`);
  }
});
