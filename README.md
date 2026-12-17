# GradGraph

**Find the earliest graduation date that fits your schedule.**

GradGraph is a degree planner for Kennesaw State University's B.S. in Computer Science. It uses a prerequisite graph and scheduling constraints to answer a question students face every registration period — *which courses do I need to take now to graduate on time?*

> **Project status** — In development. The initial release targets the CS degree, with planned support for the 10 most recent undergraduate catalog years.

## Why course order matters

Imagine you're deciding whether to take Data Structures this fall or wait until spring. You've finished Discrete Math, and your remaining courses follow this sequence.

```mermaid
flowchart LR
    DS["Data Structures"] --> A["Algorithms"]
    DM["Discrete Math"] --> A
    A --> C["Capstone"]
```

Suppose Algorithms runs only in spring and Capstone only in fall. Each prerequisite must be completed in an earlier term.

| Plan | Data Structures | Algorithms | Capstone |
| --- | --- | --- | --- |
| Take it this fall | Fall 2027 | Spring 2028 | Fall 2028 |
| Wait one semester | Spring 2028 | Spring 2029 | Fall 2029 |

Waiting one semester costs a full year in this example. GradGraph aims to flag that delay before registration and show which course caused it.

*This example uses hypothetical prerequisites and course offerings.*

## How planning will work

1. **Select your catalog year.** Apply the degree requirements from your catalog and link each rule to its source.
2. **Add your coursework.** Enter completed courses, grades, approved transfer credits, and classes in progress.
3. **Set your constraints.** Choose credit limits, work hours, summer availability, and how much time you need to travel between campuses.
4. **Compare plans.** See the earliest feasible graduation term, then compare alternatives that avoid morning classes, reduce campus trips, or spread out demanding courses.

## Under the hood

Each course is a node. An edge from one course to another means the first is a prerequisite for the second. The planner also needs to distinguish requirements like `A AND B` from `A OR B` and handle minimum grades and corequisites.

The optimizer will assign courses to terms while satisfying degree requirements and scheduling constraints. It will prioritize the earliest graduation term, then use student preferences to rank plans that finish at the same time.

When future schedules are unavailable, the planner will label projected offerings and highlight any that could change the graduation date.

## Roadmap

- [ ] Verify CS degree requirements across 10 years of KSU catalogs.
- [ ] Build an interactive prerequisite graph and highlight courses that could delay graduation.
- [ ] Generate semester plans and explain why a requested graduation date may be unreachable.
- [ ] Check section times, work conflicts, and travel between Kennesaw and Marietta.
- [ ] Compare what-if scenarios for summer courses, retakes, and projected GPA.

## Contributing

Found a missing prerequisite or a catalog rule that changed? Open an issue with the catalog year, course code, and a link to the relevant [KSU catalog](https://catalog.kennesaw.edu/) entry. Please leave student IDs and personal academic records out of public issues.

---

GradGraph is an independent student project. Confirm your degree requirements and graduation eligibility with your KSU academic advisor.
