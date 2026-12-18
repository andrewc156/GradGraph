import { expect, test } from "vitest";
import { attemptSchema } from "./recordTypes";
import { importRows, review, template } from "./recordImport";
import { approvalSchema, duplicateProblem } from "./approvals";

test.each(["ELEC 1T00", "ART 2T16", "PSYC 3T01", "CS 3T00", "CS 4T99"])(
  "a posted %s retains its number and separate credit confirmation",
  (code) => {
    const [row] = importRows(
      template +
        code.toLowerCase().replace(" ", "") +
        ",Fall 2026,3,T,transfer,completed,",
      {},
      "csv",
    );
    const pending = review(row, {});
    expect(pending.attempt).toMatchObject({
      course: code,
      accepted: null,
      credit_confirmed: false,
    });
    const confirmed = review(
      {
        ...row,
        accepted: true,
        original_course: "Art Class",
        credit_confirmed: true,
        evidence: "Posted assessment",
      },
      {},
    );
    expect(confirmed.attempt?.course).toBe(code);
    expect(confirmed.attempt?.accepted).toBe(true);
  },
);

test.each(["CS 0T00", "CS 5T00", "ELEC 1T00L", "CS 4T2"])(
  "rejects unsupported elective shape %s",
  (code) => {
    expect(attemptSchema.shape.course.safeParse(code).success).toBe(false);
  },
);

const transfer = {
  id: "a",
  course: "ELEC 1T00",
  term: "Fall 2026",
  credits: 3,
  grade: "K",
  origin: "exam",
  accepted: true,
  credit_confirmed: true,
  evidence: "Exam posting",
};
test("a generic award needs an original label and cannot be resident", () => {
  for (const original_course of ["", "-", "    "])
    expect(
      attemptSchema.safeParse({ ...transfer, original_course }).success,
    ).toBe(false);
  for (const origin of ["other", "KSU"])
    expect(
      attemptSchema.safeParse({ ...transfer, original_course: "Test", origin })
        .success,
    ).toBe(false);
});

test("approvals cannot silently select another posting with the same elective code", () => {
  const a = attemptSchema.parse({
    ...transfer,
    original_course: "AP history",
    topic: "US",
  });
  const b = attemptSchema.parse({
    ...transfer,
    original_course: "CLEP history",
    topic: "World",
  });
  const decision = approvalSchema.parse({
    kind: "degree",
    courses: [a.course],
    substitutes_for: ["HIST 2111"],
    status: "documented",
    evidence: "Synthetic",
  });
  expect(duplicateProblem([decision], [a, b])).toMatch(/matching topic/);
  expect(
    duplicateProblem([{ ...decision, topic: "US" }], [a, b]),
  ).toBeUndefined();
  expect(
    duplicateProblem([decision], [a, { ...b, original_course: "AP-HISTORY" }]),
  ).toBeUndefined();
});
