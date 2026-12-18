import { z } from "zod";
import type { Schema } from "./profile";
import { attemptSchema, awardLabel } from "./recordTypes";
import { termNumber } from "./timeline";

const { course, term } = attemptSchema.shape;
const courses = z
  .array(course)
  .max(10, "Enter up to 10 courses.")
  .refine(
    (codes) => new Set(codes).size === codes.length,
    "List each course once.",
  )
  .default([]);

export const approvalSchema = z
  .strictObject({
    kind: z.enum([
      "degree",
      "prerequisite",
      "waiver",
      "overload",
      "repeat",
      "permission",
      "pairing",
      "progression",
      "topic",
      "duplicate",
    ]),
    courses,
    substitutes_for: courses,
    rule: z.string().trim().max(90).default(""),
    crn: attemptSchema.shape.id.nullish(),
    gpa_basis: z.enum(["institutional", "cumulative"]).nullish(),
    catalog_year: z
      .string()
      .regex(/^20\d\d-20\d\d$/)
      .refine(
        (year) => Number(year.slice(5)) === Number(year.slice(0, 4)) + 1,
        "Use consecutive years for one catalog.",
      )
      .nullish(),
    status: z
      .enum(["pending", "documented", "hypothetical"])
      .default("pending"),
    evidence: z.string().trim().max(300).default(""),
    start: term.nullable().default(null),
    until: term.nullable().default(null),
    topic: z.string().trim().max(100).default(""),
    credits: z.int().min(1).max(30).nullable().default(null),
  })
  .superRefine((row, ctx) => {
    function issue(field: keyof Schema["Approval"], message: string) {
      ctx.addIssue({ code: "custom", path: [field], message });
    }
    if (
      row.gpa_basis &&
      (row.kind !== "permission" ||
        row.crn ||
        row.courses.length !== 1 ||
        !["CS 4493", "CSE 4983"].includes(row.courses[0]))
    )
      issue(
        "gpa_basis",
        "Choose a GPA only for a course permission covering CS 4493 or CSE 4983 alone.",
      );
    if (
      row.catalog_year &&
      !["degree", "progression", "waiver", "topic"].includes(row.kind)
    )
      issue("catalog_year", "Only degree decisions can have a catalog year.");
    if (
      row.crn &&
      (row.kind !== "permission" ||
        row.courses.length !== 1 ||
        !row.start ||
        row.start !== row.until)
    )
      issue(
        "crn",
        "A section permission needs one course, its CRN and one term.",
      );
    if (
      ["waiver", "overload"].includes(row.kind) &&
      (row.courses.length || row.substitutes_for.length || row.topic)
    )
      issue("courses", "This decision cannot have course or topic limits.");
    if (["repeat", "overload"].includes(row.kind) && row.rule)
      issue("rule", "This decision cannot be limited to a specific rule.");
    if (
      ["waiver", "repeat", "permission", "pairing"].includes(row.kind) &&
      (row.substitutes_for.length || row.credits != null)
    )
      issue(
        "credits",
        "Enter credit limits or substitutions separately from this decision.",
      );
    if (
      row.kind === "progression" &&
      (row.credits != null || row.substitutes_for.length || row.topic)
    )
      issue(
        "courses",
        "Limit a progression decision by catalog, rule, courses and terms.",
      );
    if (row.status === "documented" && !row.evidence)
      issue("evidence", "Cite the decision before marking it documented.");
    if (row.start && row.until && termNumber(row.until) < termNumber(row.start))
      issue("until", "The last term must be on or after the first term.");
    if (row.kind === "overload") {
      if (!row.start || row.start !== row.until)
        issue("start", "An overload applies to exactly one term.");
      if (!row.credits) issue("credits", "Enter the term credit limit.");
    } else if (row.kind === "duplicate") {
      if (
        row.courses.length !== 2 ||
        row.substitutes_for.length ||
        row.rule ||
        row.topic ||
        row.credits != null ||
        row.start ||
        row.until
      )
        issue(
          "courses",
          "List the retained code first and its duplicate second, with no other limits.",
        );
    } else if (row.kind === "topic") {
      if (!row.rule) issue("rule", "Choose the concentration requirement.");
      if (!row.topic)
        issue(
          "topic",
          "Enter the specific topic shown on the record or section.",
        );
      if (row.courses.length !== 1) issue("courses", "Identify one course.");
      if (row.substitutes_for.length || row.credits != null)
        issue("courses", "Enter substitutions or credit limits separately.");
    } else if (row.kind === "waiver") {
      if (!row.rule) issue("rule", "Choose the waived requirement.");
      if (row.rule.startsWith("minimum."))
        issue("rule", "A waiver cannot reduce the 120-hour minimum.");
    } else {
      if (!row.courses.length) issue("courses", "Enter at least one course.");
      if (
        (row.kind === "degree" || row.kind === "prerequisite") &&
        !row.substitutes_for.length
      )
        issue("substitutes_for", "Enter the courses being replaced.");
    }
  }) satisfies z.ZodType<Schema["Approval"]>;

export type Approval = z.infer<typeof approvalSchema>;

export function duplicateProblem(
  approvals: Approval[],
  attempts: {
    course: string;
    repeatable?: boolean;
    topic?: string;
    original_course?: string;
    credit_confirmed?: boolean;
  }[],
) {
  const paired = approvals.flatMap((item) =>
    item.kind === "duplicate" && item.status === "documented"
      ? item.courses
      : [],
  );
  if (new Set(paired).size !== paired.length)
    return "A course may appear in only one documented duplicate-credit decision.";
  if (attempts.some((a) => a.repeatable && paired.includes(a.course)))
    return "Confirm repeatable topics separately from duplicate course codes.";
  const awards = attempts.filter(
    (r) => r.course.endsWith("T00") && r.credit_confirmed,
  );
  if (awards.some((r) => paired.includes(r.course)))
    return "Confirm T00 awards individually before recording a duplicate course code.";
  const distinct = (rows: typeof awards) =>
    new Set(rows.map((r) => awardLabel(r.original_course ?? ""))).size;
  for (const decision of approvals) {
    if (
      decision.status !== "documented" ||
      !["degree", "prerequisite"].includes(decision.kind)
    )
      continue;
    for (const code of decision.courses) {
      const rows = awards.filter((r) => r.course === code);
      if (distinct(rows) <= 1) continue;
      const matches = rows.filter(
        (r) => r.topic?.toUpperCase() === decision.topic.toUpperCase(),
      );
      if (!decision.topic || distinct(matches) !== 1)
        return (
          "Use a matching topic to identify one " + code + " elective award."
        );
    }
  }
}

export function readApproval(form: FormData) {
  const value = (key: keyof Approval) => String(form.get(key) ?? "").trim();
  const list = (key: "courses" | "substitutes_for") =>
    value(key) ? value(key).split(",") : [];
  const kind = value("kind");
  const start = value("start") || null;
  const rule = value("rule");
  const crn = value("crn");
  return approvalSchema.safeParse({
    ...Object.fromEntries(form),
    ...(form.has("crn") && { crn: crn || null }),
    ...(form.has("gpa_basis") && { gpa_basis: value("gpa_basis") || null }),
    ...(form.has("catalog_year") && {
      catalog_year: value("catalog_year") || null,
    }),
    rule:
      kind === "prerequisite" ? (course.safeParse(rule).data ?? rule) : rule,
    courses: list("courses"),
    substitutes_for: list("substitutes_for"),
    start,
    until: kind === "overload" ? start : value("until") || (crn ? start : null),
    credits: value("credits") ? Number(value("credits")) : null,
  });
}
