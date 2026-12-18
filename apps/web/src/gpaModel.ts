import type { Inputs } from "./planModel";
import type { Profile, Schema } from "./profile";
import { settingsSchema, type Settings } from "./settings";

export const letters = settingsSchema.shape.grade.unwrap();
type Attempt = Schema["Attempt"];

export function pendingGrade(grade: Attempt["grade"]) {
  return grade == null || grade === "I" || grade === "IP" || grade === "NR";
}

export function plannedAttempts(
  inputs: Inputs,
  placements: Schema["Placement"][],
) {
  const { attempts, projected } = scenarioRequest(
    inputs,
    placements.map((p) => p.attempt),
    null,
  );
  return new Map([...attempts, ...projected].map((a) => [a.id, a]));
}

export function postedRequest({ attempts, as_of, year, approvals }: Profile) {
  return {
    attempts,
    as_of,
    year,
    approvals: approvals.filter((a) => a.kind === "duplicate"),
  } satisfies Schema["GpaRequest"];
}

export function scenarioRequest(
  { record, settings }: Inputs,
  placements: readonly Attempt[],
  target: number | null,
) {
  const seen = new Set<string>();
  const attempts: Attempt[] = [];
  const projected: Attempt[] = [];
  const commitments = new Set<string>();
  for (const row of record.attempts) {
    seen.add(row.id);
    if (
      row.status === "completed" ||
      row.origin === "exam" ||
      row.origin === "other"
    ) {
      attempts.push(row);
      continue;
    }
    const entered = letters.safeParse(row.grade);
    commitments.add(row.course);
    if (pendingGrade(row.grade) || entered.success) {
      const grade =
        settings.grades[row.course] ?? entered.data ?? settings.grade;
      projected.push({ ...row, grade });
    } else projected.push(row);
  }
  for (const row of placements) {
    if (seen.has(row.id)) continue;
    seen.add(row.id);
    const grade = commitments.has(row.course)
      ? settings.grade
      : (settings.grades[row.course] ?? settings.grade);
    projected.push({ ...row, grade });
  }
  return {
    as_of: record.as_of,
    year: record.year,
    approvals: record.approvals.filter(
      (a) => a.kind === "progression" || a.kind === "duplicate",
    ),
    attempts,
    projected,
    target,
  } satisfies Schema["GpaRequest"];
}

export function withOverride(
  settings: Settings,
  course: string,
  grade: Settings["grade"] | null,
): Settings {
  const grades = { ...settings.grades };
  if (grade) grades[course] = grade;
  else delete grades[course];
  return { ...settings, grades };
}

export function graduationGpa(snapshot: Schema["GpaSnapshot"]) {
  const basis =
    snapshot.qualifying_hours >= 30 ? "institutional" : "cumulative";
  function status({ hours, quality_points }: Schema["GpaTotals"]) {
    if (!hours) return "No GPA";
    return quality_points >= 2 * hours ? "Meets 2.00" : "Below 2.00";
  }
  const university = status(snapshot[basis]);
  return {
    basis,
    status: snapshot.credit_review?.university
      ? "Needs credit review"
      : university,
    conflict:
      !snapshot.credit_review &&
      university !== "No GPA" &&
      status(snapshot.cumulative) !== "No GPA" &&
      university !== status(snapshot.cumulative),
  };
}
