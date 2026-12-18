import { z } from "zod";
import zeroHours from "../../../data/zero_hours.json";
import repeatRules from "../../../data/sources/repeatability.json";
import repeatLinks from "../../../data/repeat_links.json";
import { academicYear, termSchema } from "./timeline";
import type { Schema } from "./profile";

const sources: Record<string, string> = repeatLinks;
const repeats: Record<
  string,
  Record<
    string,
    { hours: number[]; condition: string; locator: string; source_id: string }
  >
> = repeatRules;

export function repeatPolicy(course: string, term: string) {
  const value = termSchema.safeParse(term);
  if (!value.success) return;
  const rule = repeats[academicYear(value.data)]?.[course];
  if (!rule) return;
  const base = sources[rule.source_id];
  const page = rule.locator.match(/PDF p\. (\d+)$/)?.[1];
  return { ...rule, url: base && page ? base + "#page=" + page : base };
}

const zeroOptions: Record<string, Record<string, string>> = zeroHours.editions;

export function zeroOption(course: string, term: string) {
  const parsed = termSchema.safeParse(term);
  if (!parsed.success) return;
  const year = academicYear(parsed.data);
  const edition =
    year > zeroHours.active && !zeroOptions[year] ? zeroHours.active : year;
  return zeroOptions[edition]?.[course];
}

export type Courses = Record<
  string,
  {
    code: string;
    title: string;
    credits: number;
    detail_url?: string | null;
    listed_title?: string | null;
    variable?: number[];
    hours_year?: string;
    topic_hours?: Record<string, Schema["TopicHours"]>;
    business_url?: string;
    non_stem_url?: string;
  }
>;

export type CourseIndex = Schema["CreditDirectory"] | Schema["PageDirectory"];

export function recordCourses(
  named: Courses,
  directory?: CourseIndex | null,
): Courses {
  if (!directory) return named;
  const courses: Courses = { ...named };
  if ("edition" in directory) {
    for (const [code, entry] of Object.entries(directory.entries)) {
      if (code in named) continue;
      const url = entry.source.url;
      courses[code] = {
        code,
        title: entry.title,
        credits: entry.hours[0],
        variable: entry.hours.length > 1 ? entry.hours : [],
        hours_year: directory.edition,
        detail_url: url,
        business_url: entry.business_only ? url : undefined,
        non_stem_url: entry.non_stem ? url : undefined,
      };
    }
    return courses;
  }
  const source = directory.manifest.source;
  for (const [code, entry] of Object.entries(directory.entries)) {
    if (code in named) continue;
    const amounts = entry.hours;
    const businessPage = directory.manifest.business_only?.[code];
    const exclusionPage = directory.manifest.non_stem?.[code];
    courses[code] = {
      code,
      title: entry.title,
      credits: amounts[0],
      variable: amounts.length > 1 ? amounts : [],
      detail_url: source.url.split("#")[0] + "#page=" + entry.page,
      hours_year: source.edition,
      topic_hours: directory.manifest.topic_hours?.[code],
      non_stem_url: exclusionPage
        ? source.url.split("#")[0] + "#page=" + exclusionPage
        : undefined,
      business_url: businessPage
        ? source.url.split("#")[0] + "#page=" + businessPage
        : undefined,
    };
  }
  return courses;
}

export function printedHours(course: Courses[string]) {
  return [...new Set([course.credits, ...(course.variable ?? [])])].sort(
    (a, b) => a - b,
  );
}

export const grades = z.enum([
  "A",
  "B",
  "C",
  "D",
  "F",
  "WF",
  "W",
  "WM",
  "W#",
  "I",
  "IP",
  "NR",
  "NA",
  "S",
  "U",
  "V",
  "K",
  "T",
  "EX",
  "P",
]);
export const documentedMinimum = z.enum(["C", "B", "A"]);
export const nonletterPass = new Set(["S", "K", "T", "EX", "P"]);
export const origins = z.enum(["KSU", "transfer", "exam", "other"]);
export const statuses = z.enum(["completed", "in_progress", "planned"]);

export function normalizeCode(code: string) {
  return code
    .trim()
    .toUpperCase()
    .replace(/^([A-Z]{2,6})\s*(\d)/, "$1 $2");
}

export function transferElective(code: string) {
  return /^[A-Z]{2,6} [1-4]T\d{2}$/.test(code);
}

export function awardLabel(value: string) {
  return value
    .normalize("NFKC")
    .toUpperCase()
    .replace(/[^\p{Letter}\p{Number}]/gu, "");
}

export const learningSupport = new Set([
  "ENGL 0999",
  "MATH 0989",
  "MATH 0997",
  "MATH 0998",
  "MATH 0999",
  "STAT 0996",
]);

export const attemptSchema = z
  .strictObject({
    id: z
      .string()
      .trim()
      .regex(/^[a-zA-Z0-9_.:-]{1,80}$/),
    course: z
      .string()
      .transform(normalizeCode)
      .pipe(
        z
          .string()
          .refine(
            (value) =>
              learningSupport.has(value) ||
              transferElective(value) ||
              /^[A-Z]{2,6} [1-4]\d{3}[A-Z]?$/.test(value),
            "Enter a code such as CSE 1321L.",
          ),
      ),
    term: termSchema,
    credits: z.int().min(0).max(18),
    grade: grades.nullable().default(null),
    origin: origins.default("KSU"),
    status: statuses.default("completed"),
    topic: z.string().trim().max(100).default(""),
    accepted: z.boolean().nullable().default(null),
    original_course: z.string().trim().max(70).default(""),
    evidence: z.string().trim().max(240).default(""),
    credit_confirmed: z.boolean().default(false),
    repeatable: z.boolean().default(false),
    renewal: z.boolean().default(false),
    approved: z.union([documentedMinimum, z.boolean()]).default(false),
  })
  .superRefine((row, ctx) => {
    function issue(path: string, message: string) {
      ctx.addIssue({ code: "custom", path: [path], message });
    }
    if (row.status === "completed" && !row.grade)
      issue("grade", "Choose a grade for a completed course.");
    if (
      row.credits === 0 &&
      row.grade !== "V" &&
      !zeroOption(row.course, row.term)
    )
      issue(
        "credits",
        "Zero hours need a matching catalog option or an audited grade V.",
      );
    if (transferElective(row.course)) {
      if (row.origin !== "exam" && row.origin !== "transfer")
        issue("origin", "Choose Transfer or Exam for this elective posting.");
      if (
        row.course.endsWith("T00") &&
        row.credit_confirmed &&
        !awardLabel(row.original_course)
      )
        issue(
          "original_course",
          "Identify the original course or exam for this elective posting.",
        );
    }
    if (row.origin === "KSU" && row.accepted === false)
      issue("accepted", "Use the posted KSU grade.");
    if (row.credit_confirmed && !row.evidence)
      issue(
        "evidence",
        "Document KSU’s confirmation of the course code and credit amount.",
      );
    if ((row.repeatable || row.renewal || row.approved) && !row.evidence)
      issue("evidence", "Document the approval, renewal or repeat policy.");
    if (row.approved && !nonletterPass.has(row.grade ?? ""))
      issue(
        "approved",
        "Grade approval applies only to passing non-letter credit.",
      );
    if (row.repeatable && !row.topic)
      issue(
        "topic",
        row.course === "IS 3397"
          ? "Identify the field experience."
          : "Enter the distinct repeatable topic.",
      );
    if (
      row.repeatable &&
      !repeatPolicy(row.course, row.term)?.hours.includes(row.credits)
    )
      issue(
        "repeatable",
        "No matching repeatable credit entry for this course and term. Leave this unchecked and confirm with KSU.",
      );
  });

export type Attempt = z.infer<typeof attemptSchema>;
