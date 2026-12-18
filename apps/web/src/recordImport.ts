import Papa from "papaparse";
import { academicYear } from "./timeline";
import {
  attemptSchema,
  normalizeCode,
  transferElective,
  printedHours,
  type Attempt,
  type Courses,
} from "./recordTypes";

export const maxAttempts = 300;
const maxBytes = 256 * 1024;
const columns = [
  "course",
  "term",
  "credits",
  "grade",
  "origin",
  "status",
  "topic",
];
export const template =
  Papa.unparse([columns], { escapeFormulae: true }) + "\r\n";

export type Draft = Omit<Attempt, "grade" | "origin" | "status" | "credits"> & {
  grade: string;
  origin: string;
  status: string;
  credits: string;
  unmatched: boolean;
};

export function draft(row?: Attempt): Draft {
  return {
    id: row?.id ?? crypto.randomUUID(),
    course: "",
    term: "",
    origin: "KSU",
    status: "completed",
    topic: "",
    accepted: null,
    original_course: "",
    evidence: "",
    credit_confirmed: false,
    repeatable: false,
    renewal: false,
    approved: false,
    ...row,
    credits: row ? String(row.credits) : "",
    grade: row?.grade ?? "",
    unmatched: !!row,
  };
}

export function inCatalogYear(course: Courses[string], term: string) {
  if (!course.hours_year) return true;
  const parsed = attemptSchema.shape.term.safeParse(term);
  return parsed.success && academicYear(parsed.data) === course.hours_year;
}

export function suggestedCredit(
  course: Courses[string] | undefined,
  term: string,
) {
  return course &&
    inCatalogYear(course, term) &&
    !course.topic_hours &&
    printedHours(course).length === 1
    ? String(course.credits)
    : "";
}

export function matches(value: string, courses: Courses) {
  const query = value.trim().toLowerCase().replace(/\s+/g, "");
  if (!query || courses[normalizeCode(value)]) return [];
  const prefix = [],
    other = [];
  for (const course of Object.values(courses)) {
    const code = course.code.toLowerCase().replace(" ", "");
    if (code.startsWith(query)) prefix.push(course);
    else if (
      code.includes(query) ||
      course.title.toLowerCase().replace(/\s+/g, "").includes(query)
    )
      other.push(course);
  }
  return [...prefix, ...other];
}

export function review({ unmatched, ...row }: Draft, courses: Courses) {
  const errors: Record<string, string> = {};
  for (const [name, value] of Object.entries(row)) {
    if (typeof value === "string" && /^[=+@\-]/.test(value.trim()))
      errors[name] = "Remove the spreadsheet formula prefix.";
  }
  const parsed = attemptSchema.safeParse({
    ...row,
    grade: row.grade || null,
    credits: /^\d+$/.test(row.credits) ? Number(row.credits) : undefined,
  });
  if (!parsed.success) {
    for (const issue of parsed.error.issues) {
      const field = String(issue.path[0]);
      errors[field] ??=
        field === "credits" && issue.code !== "custom"
          ? "Enter whole credits between 0 and 18."
          : issue.code === "invalid_value"
            ? "Choose a listed value."
            : issue.message;
    }
  }
  if (
    !unmatched &&
    row.course &&
    !transferElective(normalizeCode(row.course)) &&
    !courses[normalizeCode(row.course)]
  ) {
    const count = matches(row.course, courses).length;
    if (count)
      errors.course =
        count > 1
          ? "Multiple matches. Choose a course."
          : "Confirm the course below.";
    else errors.course ??= "Confirm this code outside the catalog.";
  }
  return {
    errors,
    attempt: Object.keys(errors).length ? undefined : parsed.data,
  };
}

function checkSize(size: number) {
  if (size > maxBytes) throw new Error("Use a file or paste up to 256 KiB.");
}

export async function readCSV(file: File) {
  if (
    !/\.csv$/i.test(file.name) ||
    ![
      "",
      "text/csv",
      "text/plain",
      "application/csv",
      "application/vnd.ms-excel",
    ].includes(file.type)
  )
    throw new Error("Choose a CSV file.");
  checkSize(file.size);
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(
      await file.arrayBuffer(),
    );
  } catch {
    throw new Error("Save the file as UTF-8 CSV and try again.");
  }
}

export function importRows(
  text: string,
  courses: Courses,
  format: "csv" | "codes",
  term = "",
): Draft[] {
  checkSize(new TextEncoder().encode(text).length);
  if (/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/.test(text))
    throw new Error("Remove binary data and control characters.");
  const input = text.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
  const result =
    format === "csv"
      ? Papa.parse<string[]>(input, {
          delimiter: ",",
          skipEmptyLines: true,
          preview: maxAttempts + 2,
        })
      : {
          data: input
            .split("\n")
            .filter((line) => line.trim())
            .map((line) => [line]),
          errors: [],
        };
  if (result.errors.length)
    throw new Error("Check the quotation marks in the CSV.");
  const rows = result.data;
  const header =
    format === "csv"
      ? (rows.shift()?.map((key) => key.trim().toLowerCase()) ?? [])
      : ["course"];
  if (
    format === "csv" &&
    (header.length !== columns.length ||
      !columns.every((key) => header.includes(key)))
  )
    throw new Error("Use the seven column names in the CSV template.");
  if (!rows.length) throw new Error("Enter at least one course.");
  if (rows.length > maxAttempts)
    throw new Error("Import up to 300 rows at once.");
  return rows.map((cells, i) => {
    if (cells.length > header.length)
      throw new Error(
        `Row ${i + 2} has extra columns. Quote values that contain commas.`,
      );
    const cell = (name: string) => cells[header.indexOf(name)]?.trim() ?? "";
    const course = normalizeCode(cell("course"));
    const origin = cell("origin").toLowerCase();
    return {
      ...draft(),
      course,
      term: format === "csv" ? cell("term") : term,
      credits:
        format === "csv"
          ? cell("credits")
          : suggestedCredit(courses[course], term),
      grade: cell("grade").toUpperCase(),
      origin: !origin || origin === "ksu" ? "KSU" : origin,
      status:
        cell("status").toLowerCase().replace(/[ -]+/g, "_") || "completed",
      topic: cell("topic"),
    };
  });
}
