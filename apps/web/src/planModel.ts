import type { Profile, Schema } from "./profile";
import { planningTerms, settingsSchema, type Settings } from "./settings";

export type Plan = Schema["PlanResult"];
export type Placement = Schema["Placement"];
export type Snapshot = Schema["SectionSnapshot"];
export type Inputs = {
  kind: "degree";
  record: Profile;
  settings: Settings;
  snapshot: Snapshot | null;
};
export type Solution = { inputs: Inputs; result: Plan };
export type LoadState =
  | { state: "idle" | "loading" }
  | { state: "error"; message: string }
  | { state: "ready"; value: Plan };

export function move(
  settings: Settings,
  course: string,
  target: string | null,
): Settings {
  const pins = { ...settings.pins };
  const section_locks = { ...settings.section_locks };
  if (target) pins[course] = target;
  else delete pins[course];
  if (target !== settings.pins[course]) delete section_locks[course];
  return settingsSchema.parse({ ...settings, pins, section_locks });
}

export function identity(row: Placement) {
  return row.attempt.id;
}

export function changes(base: Plan, next: Plan) {
  const prev = new Map((base.assignments ?? []).map((a) => [identity(a), a]));
  const items = new Map((next.assignments ?? []).map((a) => [identity(a), a]));
  const keys = new Set([...prev.keys(), ...items.keys()]);
  return Array.from(keys).flatMap((key) => {
    const before = prev.get(key),
      after = items.get(key);
    if (
      before?.attempt.course === after?.attempt.course &&
      before?.attempt.topic === after?.attempt.topic &&
      before?.attempt.term === after?.attempt.term &&
      before?.crn === after?.crn &&
      before?.attempt.credits === after?.attempt.credits &&
      before?.attempt.grade === after?.attempt.grade &&
      before?.requirements.join() === after?.requirements.join()
    )
      return [];
    return [{ key, before, after }];
  });
}

export function activeTerms(settings: Settings, plan: Plan) {
  return planningTerms(settings).filter(
    (t) =>
      settings.summer ||
      !t.startsWith("Summer") ||
      Boolean(plan.loads?.[t]) ||
      t === plan.finish,
  );
}

export const metrics: Record<string, string> = {
  finish: "Calendar terms",
  enrolled_hours: "Enrolled credits",
  unlisted_sections: "Unlisted alternatives in partial schedules",
  preference_cost: "Preference penalty",
  peak: "Peak credits",
  idle_minutes: "Idle minutes",
  untimed_hours: "Credits without meeting times",
  campus_days: "Known campus weekdays across terms",
  campus_changes: "Campus changes on actual dates",
  uncertain_courses: "Courses with extra uncertainty",
  repeated_hours: "Proposed repeat hours",
};
