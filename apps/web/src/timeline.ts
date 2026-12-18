import { z } from "zod";
import type { Profile } from "./profile";

export const seasons = ["Spring", "Summer", "Fall"];
export const termSchema = z
  .string()
  .trim()
  .toLowerCase()
  .regex(
    /^(spring|summer|fall)\s*(19|20)\d{2}$/,
    "Enter a term such as Fall 2026.",
  )
  .transform(
    (value) =>
      value[0].toUpperCase() + value.slice(1).replace(/\s*(\d{4})$/, " $1"),
  );

const yearSchema = z
  .string()
  .regex(/^(19|20)\d{2}-\d{4}$/)
  .refine(
    (year) => Number(year.slice(0, 4)) + 1 === Number(year.slice(5)),
    "Enter consecutive years, such as 2026-2027.",
  );
const period = yearSchema.or(termSchema);
export const timelineSchema = z.strictObject({
  attended: z.array(period).max(600).default([]),
  complete: z.boolean().default(false),
  terminated: z.boolean().nullable().default(false),
  major_change: period.nullable().default(null),
  readmission: period.nullable().default(null),
  reinstatement: period.nullable().default(null),
  exceptions: z.record(yearSchema, z.string().max(300)).default({}),
});
export type Timeline = z.infer<typeof timelineSchema>;

export function termNumber(value: string) {
  const [season, year] = value.split(" ");
  return Number(year) * 3 + seasons.indexOf(season);
}

export function academicYear(period: string) {
  if (period.includes("-")) return period;
  const [season, year] = period.split(" ");
  const start = Number(year) - Number(season !== "Fall");
  return start + "-" + (start + 1);
}

export function attendedYears(timeline: Timeline, through: string) {
  return new Set(
    timeline.attended
      .filter((p) =>
        p.includes("-")
          ? p <= academicYear(through)
          : termNumber(p) <= termNumber(through),
      )
      .map(academicYear),
  );
}

export function attendance(profile: Profile) {
  return [
    ...new Set(
      profile.attempts
        .filter(
          (a) =>
            a.origin === "KSU" &&
            a.status !== "planned" &&
            termNumber(a.term) <= termNumber(profile.as_of) &&
            !["K", "T", "EX", "NA"].includes(a.grade ?? ""),
        )
        .map((a) => academicYear(a.term)),
    ),
  ].sort();
}
