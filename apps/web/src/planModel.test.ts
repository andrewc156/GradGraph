import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { changes } from "./planModel";
import { PlanDiff } from "./PlanDiff";
import { placement, singleCourse } from "./plan.fixture";

it.each([{ topic: "Graph theory" }, { course: "CS 4491" }])(
  "shows %o on an existing attempt with unchanged hours, grade and term",
  (value) => {
    const after = { ...placement, attempt: { ...placement.attempt, ...value } };
    const next = { ...singleCourse, assignments: [after] };
    expect(changes(singleCourse, next)).toEqual([
      { key: placement.attempt.id, before: placement, after },
    ]);
    const text = renderToStaticMarkup(
      createElement(PlanDiff, { base: singleCourse, next }),
    );
    expect(text).toContain(Object.values(value)[0]);
    expect(text).toContain(
      value.topic ? placement.attempt.topic : placement.attempt.course,
    );
    expect(text).not.toContain(placement.attempt.evidence);
  },
);

it("reports no course changes if only the order changes", () => {
  const other = {
    ...placement,
    attempt: { ...placement.attempt, id: "two", course: "CS 3503" },
  };
  expect(
    changes(
      { ...singleCourse, assignments: [placement, other] },
      { ...singleCourse, assignments: [other, placement] },
    ),
  ).toEqual([]);
});
