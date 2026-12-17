import { test, expect } from "vitest";
import { changes } from "./sampleModel";
test("only changed placements are highlighted regardless of order", () => {
  const original = [
    { course: "CS 3305", term: 0 },
    { course: "CS 4306", term: 2 },
  ];
  expect(
    changes(original, [original[1], { course: "CS 3305", term: 1 }]),
  ).toEqual(["CS 3305"]);
  expect(changes(original, original)).toEqual([]);
});
