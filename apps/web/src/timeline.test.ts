import { expect, test } from "vitest";
import {
  academicYear,
  attendance,
  attendedYears,
  timelineSchema,
} from "./timeline";
import { exampleProfile } from "./profile";
test("a lone summer belongs to the preceding fall and planned terms never establish attendance", () => {
  expect(academicYear("Summer 2026")).toBe("2025-2026");
  expect(academicYear("Spring 2027")).toBe("2026-2027");
  const row = exampleProfile.attempts[0];
  expect(
    attendance({
      ...exampleProfile,
      attempts: [
        { ...row, term: "Summer 2026" },
        { ...row, term: "Spring 2027", status: "planned" },
        { ...row, term: "Spring 2022", origin: "transfer" },
      ],
    }),
  ).toEqual(["2025-2026"]);
});

test("automatic attendance uses KSU enrollment through the audit term", () => {
  const row = exampleProfile.attempts[0];
  expect(
    attendance({
      ...exampleProfile,
      as_of: "Fall 2026",
      attempts: [
        { ...row, term: "Fall 2023", grade: "K" },
        { ...row, term: "Summer 2025", grade: "T" },
        { ...row, term: "Spring 2026", grade: "EX" },
        { ...row, term: "Summer 2026", grade: "NA" },
        { ...row, term: "Fall 2026", status: "in_progress", grade: null },
        { ...row, term: "Fall 2027" },
      ],
    }),
  ).toEqual(["2026-2027"]);
});
test("imported exact terms retain their event dates and count in the right year", () => {
  const t = timelineSchema.parse({
    attended: ["summer2025", "Spring 2026", "2026-2027", "Fall 2027"],
    readmission: "summer 2025",
  });
  expect(t.readmission).toBe("Summer 2025");
  expect([...attendedYears(t, "Fall 2025")]).toEqual(["2024-2025"]);
  expect([...attendedYears(t, "Fall 2026")]).toEqual([
    "2024-2025",
    "2025-2026",
    "2026-2027",
  ]);
  expect(t.attended[0]).toBe("Summer 2025");
});
test.each([
  { attended: ["2024-2036"] },
  { major_change: "2025" },
  { readmission: "Autumn 2024" },
  { exceptions: { "2025-2027": "Decision" } },
])("reject malformed timeline %o", (input) => {
  expect(timelineSchema.safeParse(input).success).toBe(false);
});
