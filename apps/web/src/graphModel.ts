import type { Schema } from "./profile";

type Predicate = Schema["Predicate"];
type Registration = Pick<
  Schema["Registration"],
  "rule" | "permission" | "gpa" | "semester_corequisite"
> &
  Partial<Pick<Schema["Registration"], "coverage">>;
type Enrollment = Pick<
  Schema["Evidence"],
  "course" | "term" | "used" | "matches"
> & { transfer?: boolean };
type Link = Schema["Link"];

export type Dependency = {
  source: string;
  target: string;
  timing: string;
  minimum: Predicate["minimum_grade"] | null;
  option: string;
  used: boolean;
  delay?: Link;
  approval?: number;
  replaces?: string;
};

export function timingLabel(timing: string) {
  switch (timing) {
    case "prior":
      return "Prior term";
    case "prior_or_same":
      return "Prior or same term";
    case "same_term":
      return "Same term only";
    default:
      return "Timing unconfirmed";
  }
}

function registrationRule(
  target: string,
  entry: Registration,
  legacy: Set<string>,
  matches: Schema["PrerequisiteMatch"][],
) {
  const links: Dependency[] = [];
  let group = 0;
  let permission = false;

  function describe(rule: Predicate, option = ""): string {
    switch (rule.operator) {
      case "all_of":
      case "any_of": {
        const alternatives = rule.operator === "any_of";
        const id = alternatives ? ++group : 0;
        const parts = (rule.children ?? []).map((child, index) =>
          describe(
            child,
            alternatives
              ? [option, `${id}.${index + 1}`].filter(Boolean).join("/")
              : option,
          ),
        );
        if (!parts.length) return "No listed prerequisites";
        if (parts.length === 1) return parts[0];
        return "(" + parts.join(alternatives ? " OR " : " AND ") + ")";
      }
      case "permission":
        permission = true;
        return rule.note;
      case "earned":
        return `${rule.hours} earned hours before this term`;
      case "standing":
        return `${rule.hours} earned institutional hours before this term`;
      case "prior":
      case "prior_or_same":
      case "same_term": {
        const source = rule.course;
        if (!source) return "Course unconfirmed";
        const route = matches.filter(
          (m) =>
            m.required === source &&
            m.timing === rule.operator &&
            m.minimum_grade === rule.minimum_grade,
        );
        const gate = {
          target,
          timing: rule.operator,
          minimum: rule.operator === "same_term" ? null : rule.minimum_grade,
          option,
        };
        links.push({
          ...gate,
          source,
          used:
            legacy.has(source) ||
            route.some((m) => m.course === source && !m.approval),
        });
        const included = new Set<string>();
        for (const m of route) {
          const key = m.course + ":" + m.approval;
          if (!m.approval || included.has(key)) continue;
          included.add(key);
          links.push({
            ...gate,
            source: m.course,
            used: true,
            replaces: source,
            approval: m.approval,
          });
        }
        if (rule.operator === "same_term") return `${source} (enroll together)`;
        if (rule.operator === "prior_or_same")
          return `${source} (${rule.minimum_grade} or better in a prior term, or enroll together)`;
        return `${source} (${rule.minimum_grade} or better, prior term)`;
      }
    }
  }

  let text =
    entry.coverage === "unconfirmed"
      ? "Current prerequisites are unconfirmed."
      : describe(entry.rule);
  if (entry.coverage === "prior_edition")
    text = "Earlier description · " + text;
  if (entry.semester_corequisite) {
    const lab = describe({
      operator: "same_term",
      course: entry.semester_corequisite,
      minimum_grade: "C",
      note: "",
    });
    text += ` AND ${lab} (Owl Express)`;
  }
  if (entry.permission && !permission) text += " AND department permission";
  if (entry.gpa) {
    const basis =
      entry.gpa.basis === "institutional"
        ? "institutional"
        : "department-confirmed";
    text += ` AND ${basis} GPA of at least ${(entry.gpa.hundredths / 100).toFixed(2)} before this term`;
    if (entry.gpa.good_standing) text += " AND good academic standing";
  }
  return { text, links };
}

export function buildGraph({
  courses,
  enrollments,
  selected,
  chain,
  full,
  includeOutside = true,
}: {
  courses: Record<string, Registration>;
  enrollments: Enrollment[];
  selected: string;
  chain: Link[];
  full: boolean;
  includeOutside?: boolean;
}) {
  const planned = new Map(enrollments.map((e) => [e.course, e.term]));
  const rules = new Map<string, string>();
  const links: Dependency[] = [];
  const codes = new Set([selected]);
  const outside = new Set<string>();
  for (const target of new Set([...Object.keys(courses), ...planned.keys()])) {
    const attempts = enrollments.filter((e) => e.course === target);
    const used = new Set(attempts.flatMap((e) => e.used));
    const legacy = new Set(
      attempts.flatMap((e) => (e.matches?.length ? [] : e.used)),
    );
    const matches = attempts.flatMap((e) => e.matches ?? []);
    const external = attempts.length > 0 && attempts.every((e) => e.transfer);
    const entry = external ? undefined : courses[target];
    if (external)
      rules.set(target, "Confirm prerequisites with the outside institution.");
    const rule = entry && registrationRule(target, entry, legacy, matches);
    if (rule) rules.set(target, rule.text);
    const incoming = rule?.links ?? [];
    for (const source of used) {
      if (!incoming.some((link) => link.source === source)) {
        incoming.push({
          source,
          target,
          timing: "",
          minimum: null,
          option: "",
          used: true,
        });
      }
    }
    const inPlan = full && planned.has(target);
    if (inPlan) codes.add(target);
    for (const link of incoming) {
      const delay = chain.find(
        (step) =>
          step.source === link.source &&
          step.target === target &&
          step.timing === link.timing,
      );
      const successor = link.source === selected;
      const outsidePlan = successor && !planned.has(target) && !delay;
      if (outsidePlan) outside.add(target);
      if (
        inPlan ||
        target === selected ||
        (successor && (includeOutside || !outsidePlan)) ||
        delay
      )
        links.push({ ...link, delay });
    }
  }
  for (const delay of chain) {
    const { source, target, timing } = delay;
    if (!links.some((link) => link.delay === delay))
      links.push({
        source,
        target,
        timing,
        minimum: null,
        option: "",
        used: false,
        delay,
      });
  }
  for (const link of links) {
    codes.add(link.source);
    codes.add(link.target);
  }
  return {
    codes: [...codes],
    links,
    planned,
    rules,
    selected,
    full,
    chain,
    outside: outside.size,
  };
}

export function layoutGraph(
  graph: ReturnType<typeof buildGraph>,
  terms: string[],
) {
  const { codes, links, planned, selected, full, chain } = graph;
  const columns = new Map<string, number>();
  if (full) {
    const occupied = new Set(planned.values());
    const activeTerms = terms.filter((term) => occupied.has(term));
    for (const code of codes) {
      const term = planned.get(code);
      const successor = links.some(
        (l) => l.source === selected && l.target === code,
      );
      columns.set(
        code,
        term ? activeTerms.indexOf(term) : successor ? activeTerms.length : -1,
      );
    }
  } else {
    columns.set(selected, 0);
    for (const link of links) {
      if (link.target === selected) columns.set(link.source, -1);
    }
    chain.forEach((step, index) => columns.set(step.target, index + 1));
  }

  const rows = new Map<number, string[]>();
  for (const code of codes) {
    const column = columns.get(code) ?? 1;
    const row = rows.get(column) ?? [];
    row.push(code);
    rows.set(column, row);
  }
  const priority = new Set(
    links.filter((l) => l.used).flatMap((l) => [l.source, l.target]),
  );
  const measured = new Set([selected, ...chain.map((step) => step.target)]);
  function rank(code: string) {
    return measured.has(code) ? 0 : priority.has(code) ? 1 : 2;
  }
  return [...rows].flatMap(([column, courses]) => {
    courses.sort((a, b) => rank(a) - rank(b));
    return courses.map((code, index) => ({
      code,
      x: column * 255,
      y: Math.ceil(index / 2) * (index % 2 ? -1 : 1) * 112,
    }));
  });
}
