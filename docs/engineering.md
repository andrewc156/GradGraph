# GradGraph engineering report

## Use GitHub Pages

[Open GradGraph](https://andrewc156.github.io/GradGraph/). The landing page includes two checked sample results, the original and the summer move. A new scenario or a full plan starts a Web Worker. It loads about 27 MiB of assets before HTTP compression, including the Python runtime, course data and WebAssembly solver. All calculations run in the browser. An interrupted download can be retried by opening the planner again.

The [build](../scripts/build_pages.py) packages the same Python planner, rules and independent replay used by the CLI. Pyodide runs the planner and the [model adapter](../apps/pages/cp_model.py) encodes integer constraints for CP-SAT. The [model checks](../tests/test_pages.py) compare the browser and native protobufs, including signs, objectives and assumptions. The [site tests](../apps/web/pages-tests/site.spec.ts) exercise the app from a project subdirectory with no API server. They import all 32 complete synthetic transcripts and check missing-project and low-grade cases in every year.

The hosted default search budget is 20 seconds per plan. The first search on a cold WebKit worker took about 1.6 seconds to prove the initial lower bounds, exceeding the native 1.4-second limit for that step. The WebAssembly build allows up to four seconds for this step within the overall budget. The local default remains six seconds per plan. A slow device can time out. The app displays the resulting proof status. Moving a private plan file between solver versions preserves the inputs and requires a fresh solve.

Browser saving is optional and unencrypted. Other sites on the same origin can access a saved browser copy. For sensitive work, use the local installation or keep the session unsaved. Never send private plan files to the repository.

After `make install`, run `make test-pages` to build and test locally. The build uses npm lockfiles and checks the SHA-256 of each downloaded Python wheel and license. It copies only the static site into `apps/pages/dist`. The [workflow](../.github/workflows/ci.yml) runs both the local and Pages tests. Successful pushes or manual runs on `main` publish that artifact to the `github-pages` environment. A pull request runs the checks without deploying. To check a deployment with synthetic records, run the following from the repository root.

```sh
GRADGRAPH_PAGES_URL=https://andrewc156.github.io/GradGraph/ \
  npm --prefix apps/web run e2e -- --config=playwright.pages.config.ts
```

## Run the local release

Run `make install`, then `make demo`. Open [GradGraph](http://127.0.0.1:8000) and follow the [walkthrough](../README.md). The app, CLI and API use the same local planner. After installation they run offline without credentials.

The six-course example is synthetic. The afternoon section conflicts with work. A morning class preserves Fall 2027. Moving Data Structures to summer pushes Senior Project to Spring 2028. The [full degree example](../fixtures/degree.json) has 93 posted credits and synthetic sections.

## What passed

- On a clean export of `d556d63`, `make verify` passed formatting, catalog checks, API generation, production builds, 2,716 Python tests, 217 web unit tests and 81 Chromium tests. All 364 tracked files stayed byte-identical. The [Linux workflow](https://github.com/andrewc156/GradGraph/actions/runs/50412044811) passed on that same commit.
- All 81 [browser tests](../apps/web/e2e) also passed in Firefox and WebKit. They cover keyboard moves, mobile layouts, deadline recovery, GPA, import, export, reload and deletion. Automated accessibility checks cannot certify screen-reader or physical phone use.
- [Enumeration](../tests/test_enumeration.py) checked 4,096 placements per sample scenario. The five feasible counts were 60, 6, 6, 6 and 0. Moving CS 4306 alone with the higher summer cap preserved the finish. The solver matched [100 random curricula](../tests/test_random_curricula.py) and their relaxations. All three priorities matched [independent rankings](../tests/test_plan_objectives.py) of 966 feasible assignments among 5,760 combinations.
- `make stress-audits` rejected 18,910 invalid exchanges of equal-hour awards. In [256 stress cases](benchmarks/stress.json) across 32 pathways, 234 plans were optimal and 6 more were feasible. All 240 passed independent replay. [Giving each unresolved case 15 seconds](optimization.md#recheck-a-time-limit) proved the six remaining plans optimal with unchanged dates. Eleven cases stayed infeasible and five lacked current offerings or replacements for older courses. Proof counts can vary with system load.

The [plan checker](../packages/planner/plan_check.py) rebuilds the result from serialized data without using CP-SAT. Some academic logic is shared, including the candidate set, credit choices, enrollment eligibility, term limits and duplicate credit rules. A mistake in a shared rule can survive replay. The original-source checks, separately transcribed examples and exhaustive small cases test those assumptions independently.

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
