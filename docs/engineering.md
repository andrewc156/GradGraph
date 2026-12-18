# GradGraph engineering report

## Run the local release

Run `make install`, then `make demo`. Open [GradGraph](http://127.0.0.1:8000) and follow the [walkthrough](../README.md). The app, CLI and API use the same local planner. After installation they run offline without credentials.

The six-course example is synthetic. The afternoon section conflicts with work. A morning class preserves Fall 2027. Moving Data Structures to summer pushes Senior Project to Spring 2028. The [full degree example](../fixtures/degree.json) has 93 posted credits and synthetic sections.

## What passed

- On a clean export of `8833afc`, `make verify` passed formatting, catalog checks, API generation, production builds, 2,715 Python tests, 217 web unit tests and 81 Chromium tests. All 363 tracked files stayed byte-identical. The demo and CLI matched the saved example. One [additional regression test](import.md#verify-the-december-18-2026-timing) now checks the recorded Owl Express timings. These are local results. The [Linux workflow](../.github/workflows/ci.yml) runs on push or pull request.
- All 81 [browser tests](../apps/web/e2e) also passed in Firefox and WebKit. They cover keyboard moves, mobile layouts, deadline recovery, GPA, import, export, reload and deletion. Automated accessibility checks cannot certify screen-reader or physical phone use.
- [Enumeration](../tests/test_enumeration.py) checked 4,096 placements per sample scenario. The five feasible counts were 60, 6, 6, 6 and 0. Moving CS 4306 alone with the higher summer cap preserved the finish. The solver matched [100 random curricula](../tests/test_random_curricula.py) and their relaxations. All three priorities matched [independent rankings](../tests/test_plan_objectives.py) of 966 feasible assignments among 5,760 combinations.
- `make stress-audits` rejected 18,910 invalid exchanges of equal-hour awards. In [256 stress cases](benchmarks/stress.json) across 32 pathways, 234 plans were optimal and 6 more were feasible. All 240 passed independent replay. [Giving each unresolved case 15 seconds](optimization.md#recheck-a-time-limit) proved the six remaining plans optimal with unchanged dates. Eleven cases stayed infeasible and five lacked current offerings or replacements for older courses. Proof counts can vary with system load.

The [plan checker](../packages/planner/plan_check.py) rebuilds the result from serialized data without using CP-SAT. It shares the candidate set from `domain`, the credit choices from `credit_options` and the eligibility rules in `enrollment_check`. A mistake in a shared rule can survive replay. The original-source checks, separately transcribed examples and exhaustive small cases test those assumptions independently.

## Measured performance

| Synthetic workload | Local API median | Click to visible result | Result under modeled assumptions |
|---|---:|---:|---|
| Six remaining courses | 3.2 ms | 31.8 ms | Optimal, Fall 2027 |
| First year, no posted credit | 297.1 ms | 568.0 ms | Optimal, Summer 2029, 120 credits, peak 17 |
| One 93-credit record, all 11 editions | 2,173.6 ms | 2,231.3 ms | Six optimal projections and five incomplete |

Run `make benchmark` and `make benchmark-browser` separately. The [API trials](benchmarks/api.json) used FastAPI’s in-process test client and include response serialization. The [Chromium trials](benchmarks/browser.json) measure from click to the first frame showing a result. Each used one warmup and five interleaved trials per workload on an eight-core Apple M3, macOS 27.2, Python 3.12.7, OR-Tools 9.15.6755, Node.js 24.24.0 and Chromium 160.0.8195.19. One solver worker used seed 0 and a five-second sample limit or six seconds per full degree solve.

## Evidence and limits

The [catalog report](catalogs.md) links all 11 independently checked degree, core and policy sets. The [original-source replay](import.md#replay-the-original-evidence) checked 55 articles, 1,351 named course entries, 26,721 PDF index entries, 54 supplemental descriptions and 4,053 semester lookups. Nine lookups lacked a listing. Every other amount matched an allowed value. The two [Owl Express queues](import.md#check-a-semester-in-owl-express) covered 4,338 unique course and term pairs including 126 blank responses. A blank gives no evidence of cancellation or replacement.

Matching the [live request history](benchmarks/owl.csv) with both workers’ completion logs gave 2,222 requests after the switch to 0.5 seconds. The minimum wait after a response was 0.50007 seconds overall and 0.50020 seconds across 381 changes of worker within that setting. No live throttling occurred. [Transport tests](../tests/test_fetch_owl.py) exercised the shared two-second fallback, exponential retries and longer server waits.

The synthetic 93-credit example applies 67 hours in 2016–18, 81 in 2018–20 and 87 in 2020–21. Projecting those five finishes needs decisions on older CS numbers, separate labs or MATH 2332. The 2021–22 example applies 90 hours and finishes in Spring 2028. The last five editions apply 93 and finish in Fall 2027. Only 2026–27 is on this record.

Confirm 2016–20 field science choices, substitutions, grade exceptions and individual permissions with advising. [Enrollment evidence](registration.md) covers 1,316 current entries and 1,622 routes, counting a course with no prerequisites as one route. Five older entries are provisional and 25 are unconfirmed. Opening the search to more electives can change the [optimum](optimization.md). The planner projects 2026–27 policies forward. [Forecasts](offerings.md) cannot establish seats or meeting times. GradGraph cannot register students or certify graduation.
