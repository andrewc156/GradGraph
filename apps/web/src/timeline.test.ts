import { expect, test } from "vitest";
import { academicYear, attendance } from "./timeline";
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
