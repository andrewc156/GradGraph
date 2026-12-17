import { z } from "zod";
import type { Profile } from "./profile";

export const timelineSchema = z.strictObject({
  attended: z
    .array(z.string().regex(/^20\d\d-20\d\d$/))
    .max(100)
    .default([]),
  complete: z.boolean().default(false),
  terminated: z.boolean().nullable().default(false),
  major_change: z.string().nullable().default(null),
  readmission: z.string().nullable().default(null),
  reinstatement: z.string().nullable().default(null),
  exceptions: z.record(z.string(), z.string().max(300)).default({}),
});
export type Timeline = z.infer<typeof timelineSchema>;

export function academicYear(term: string) {
  const [season, year] = term.split(" ");
  const start = Number(year) - Number(season !== "Fall");
  return start + "-" + (start + 1);
}

export function attendance(profile: Profile) {
  return [
    ...new Set(
      profile.attempts
        .filter((a) => a.origin === "KSU" && a.status !== "planned")
        .map((a) => academicYear(a.term)),
    ),
  ].sort();
}
