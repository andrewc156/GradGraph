import { describe, expect, it } from "vitest";
import type { Schema } from "./profile";
import { buildGraph, layoutGraph, timingLabel } from "./graphModel";

type Rule = Schema["Predicate"];
function rule(operator: Rule["operator"], fields: Partial<Rule> = {}): Rule {
  return { operator, minimum_grade: "C", note: "", ...fields };
}
const prior = (course: string) => rule("prior", { course });
const all = (...children: Rule[]) => rule("all_of", { children });
const any = (...children: Rule[]) => rule("any_of", { children });
const entry = (rule: Rule) => ({ rule, permission: false });
const selected = "CS 3305";
const terms = ["Spring 2027", "Fall 2027", "Spring 2028", "Fall 2028"];
const courses = {
  "CS 4492": entry(any(prior("CS 4265"), prior("CS 4270"))),
  "CS 4265": entry(
    all(prior(selected), any(prior("CS 3410"), prior("CSE 3153"))),
  ),
  [selected]: entry(
    all(
      any(prior("MATH 2345"), prior("CSE 2300")),
      any(
        all(prior("CSE 1322"), prior("CSE 1322L")),
        rule("prior", { course: "MTRE 2710", minimum_grade: "B" }),
      ),
    ),
  ),
  "CSE 1322": entry(rule("prior_or_same", { course: "CSE 1322L" })),
  "CSE 1322L": entry(rule("same_term", { course: "CSE 1322" })),
};
const scenario = {
  selected,
  courses,
  chain: [],
  full: false,
  enrollments: [
    {
      course: selected,
      term: terms[0],
      used: ["CSE 2300", "CSE 1322", "CSE 1322L"],
    },
    { course: "CS 4265", term: terms[1], used: [selected, "CS 3410"] },
    { course: "CS 4492", term: terms[2], used: ["CS 4270"] },
    { course: "ENGL 1102", term: terms[2], used: [] },
  ],
};

describe("course dependencies", () => {
  it("keeps historical course descriptions separate from confirmed prerequisites", () => {
    const result = buildGraph({
      ...scenario,
      selected: "CS 1301",
      full: true,
      courses: {
        "CS 1301": { ...entry(all()), coverage: "unconfirmed" },
        "CS 3642": { ...entry(prior("CS 3305")), coverage: "prior_edition" },
      },
      enrollments: [],
    });
    expect(result.rules.get("CS 1301")).toBe(
      "Current prerequisites are unconfirmed.",
    );
    expect(result.rules.get("CS 3642")).toMatch(/Earlier description.*CS 3305/);
  });
  it("distinguishes a semester lab from catalog prerequisites", () => {
    const lecture = "ECET 2300";
    const lab = "ECET 2300L";
    const result = buildGraph({
      ...scenario,
      selected: lecture,
      courses: {
        [lecture]: { ...entry(prior("ECET 2111")), semester_corequisite: lab },
        [lab]: entry(rule("prior_or_same", { course: lecture })),
      },
      enrollments: [{ course: lecture, term: terms[0], used: [lab] }],
    });
    expect(result.rules.get(lecture)).toContain(
      "AND ECET 2300L (enroll together) (Owl Express)",
    );
    expect(result.links).toContainEqual(
      expect.objectContaining({
        source: lab,
        target: lecture,
        timing: "same_term",
        used: true,
      }),
    );
  });
  it("focuses on planned successors while retaining every entry route", () => {
    const input = {
      ...scenario,
      courses: { ...courses, "CS 9999": entry(prior(selected)) },
      includeOutside: false,
    };
    const focus = buildGraph(input);
    expect(focus.outside).toBe(1);
    expect(focus.codes).not.toContain("CS 9999");
    expect(focus.codes).toEqual(
      expect.arrayContaining(["CS 4265", "MTRE 2710"]),
    );
    expect(buildGraph({ ...input, includeOutside: true }).codes).toContain(
      "CS 9999",
    );
  });
  it("keeps the lecture and lab together as one option in the second OR group", () => {
    const { rules, links, codes } = buildGraph(scenario);
    expect(rules.get(selected)).toBe(
      "((MATH 2345 (C or better, prior term) OR CSE 2300 (C or better, prior term)) AND ((CSE 1322 (C or better, prior term) AND CSE 1322L (C or better, prior term)) OR MTRE 2710 (B or better, prior term)))",
    );
    expect(
      links
        .filter((l) => l.target === selected)
        .map((l) => [l.source, l.option, l.used]),
    ).toEqual([
      ["MATH 2345", "1.1", false],
      ["CSE 2300", "1.2", true],
      ["CSE 1322", "2.1", true],
      ["CSE 1322L", "2.1", true],
      ["MTRE 2710", "2.2", false],
    ]);
    expect(codes).toContain("CS 4265");
    expect(codes).not.toContain("CS 3410");
    expect(codes).not.toContain("CS 4492");
    expect(links.some((link) => link.delay)).toBe(false);
  });

  it("includes isolated placements and alternatives of downstream courses only in the full plan", () => {
    const graph = buildGraph({ ...scenario, full: true });
    expect(graph.codes).toEqual(
      expect.arrayContaining(["ENGL 1102", "CS 4492", "CS 3410", "CS 4270"]),
    );
    const nodes = layoutGraph(graph, terms);
    for (const a of nodes) {
      for (const b of nodes) {
        if (a.code !== b.code)
          expect(Math.abs(a.x - b.x) >= 178 || Math.abs(a.y - b.y) >= 96).toBe(
            true,
          );
      }
    }
  });

  it("keeps both directions of a concurrent pair without duplicating nodes", () => {
    const { links, codes } = buildGraph({ ...scenario, selected: "CSE 1322" });
    expect(codes.sort()).toEqual([selected, "CSE 1322", "CSE 1322L"]);
    expect(links.find((l) => l.timing === "same_term")?.minimum).toBeNull();
    expect(links.map((l) => timingLabel(l.timing))).toEqual([
      "Prior term",
      "Prior or same term",
      "Same term only",
    ]);
  });

  it("shows the measured path beyond direct links even when the baseline used another option", () => {
    const chain = [
      {
        source: selected,
        target: "CS 4265",
        timing: "prior",
        rule_id: "first",
        before: terms[1],
        after: terms[2],
      },
      {
        source: "CS 4265",
        target: "CS 4492",
        timing: "prior",
        rule_id: "second",
        before: terms[2],
        after: terms[3],
      },
    ];
    const graph = buildGraph({ ...scenario, chain });
    expect(graph.links.filter((l) => l.delay)).toHaveLength(2);
    expect(graph.links.find((l) => l.target === "CS 4492")).toMatchObject({
      used: false,
      delay: chain[1],
      minimum: "C",
    });
    expect(graph.codes).not.toContain("CS 4270");
    const path = layoutGraph(graph, terms)
      .sort((a, b) => a.x - b.x)
      .map((n) => n.code);
    expect(path.slice(-3)).toEqual([selected, "CS 4265", "CS 4492"]);
  });

  it("reports a used substitute without attributing the listed course's grade or timing to it", () => {
    const graph = buildGraph({
      ...scenario,
      enrollments: [{ course: selected, term: terms[0], used: ["CS 1001"] }],
    });
    expect(graph.links.find((l) => l.source === "CS 1001")).toMatchObject({
      used: true,
      minimum: null,
      timing: "",
    });
    expect(graph.links.find((l) => l.source === "CSE 1322")?.used).toBe(false);
  });

  it("keeps the decision, grade and timing of a substitute even if its code is another route", () => {
    const { links } = buildGraph({
      ...scenario,
      enrollments: [
        {
          course: selected,
          term: terms[0],
          used: ["CSE 1322"],
          matches: [
            {
              course: "CSE 1322",
              required: "MTRE 2710",
              attempt_id: "second",
              grade: "A",
              term: "Fall 2026",
              timing: "prior",
              minimum_grade: "B",
              approval: 3,
            },
          ],
        },
      ],
    });
    expect(links.filter((l) => l.used)).toEqual([
      {
        source: "CSE 1322",
        target: selected,
        timing: "prior",
        minimum: "B",
        option: "2.2",
        replaces: "MTRE 2710",
        approval: 3,
        used: true,
      },
    ]);
    expect(
      links.filter((l) => l.source === "CSE 1322" && !l.used),
    ).toHaveLength(1);
  });

  it("preserves the actual timing when two gates name the same course", () => {
    const { links } = buildGraph({
      ...scenario,
      courses: {
        [selected]: entry(
          any(
            prior("CS 3000"),
            rule("prior_or_same", { course: "CS 3000", minimum_grade: "B" }),
          ),
        ),
      },
      enrollments: [
        {
          course: selected,
          term: terms[0],
          used: ["CS 3000"],
          matches: [
            {
              course: "CS 3000",
              required: "CS 3000",
              attempt_id: "concurrent",
              grade: "A",
              term: terms[0],
              timing: "prior_or_same",
              minimum_grade: "B",
            },
          ],
        },
      ],
    });
    expect(links.map((l) => [l.timing, l.used])).toEqual([
      ["prior", false],
      ["prior_or_same", true],
    ]);
  });

  it("keeps prior GPA tests and standing outside the course links", () => {
    const { links, rules } = buildGraph({
      ...scenario,
      enrollments: [],
      courses: {
        [selected]: {
          ...entry(rule("standing", { hours: 90 })),
          gpa: { hundredths: 250, basis: "department", good_standing: true },
        },
      },
    });
    expect(rules.get(selected)).toContain(
      "GPA of at least 2.50 before this term AND good academic standing",
    );
    expect(links).toEqual([]);
  });

  it("keeps standing and permission as conditions without fabricating course links", () => {
    const { links, rules } = buildGraph({
      ...scenario,
      enrollments: [],
      courses: {
        [selected]: entry(
          all(
            rule("standing", { hours: 90 }),
            rule("earned", { hours: 30 }),
            rule("permission", { note: "Department approval" }),
          ),
        ),
      },
    });
    expect(rules.get(selected)).toBe(
      "(90 earned institutional hours before this term AND 30 earned hours before this term AND Department approval)",
    );
    expect(links).toEqual([]);
  });
});

it("a transfer can support a KSU successor without requiring KSU courses at the outside school", () => {
  const transfer = {
    course: selected,
    term: terms[0],
    used: [],
    transfer: true,
  };
  const graph = buildGraph({
    ...scenario,
    enrollments: [transfer, scenario.enrollments[1]],
  });
  expect(graph.rules.get(selected)).toContain("outside institution");
  expect(graph.links.filter((link) => link.target === selected)).toEqual([]);
  expect(
    graph.links.some((link) => link.source === selected && link.used),
  ).toBe(true);
  const retake = buildGraph({
    ...scenario,
    enrollments: [transfer, ...scenario.enrollments],
  });
  expect(retake.rules.get(selected)).toContain("CSE 2300");
});
