# GradGraph implementation sequence

Start at 449da43. The repository has a source index and a specification. There is no executable baseline.

1. Run the six-course sample. Check all 4,096 placements for each scenario independently. Exercise a move and restore through the web app.
2. Check the current degree, core and policies. Test allocation with complete records, missing courses and grade boundaries in all four pathways.
3. Check each earlier edition against its own source. Compare approved choices, grade requirements, course changes and eligibility. Mark gaps.
4. Integrate dated section bundles, shifts, travel, offerings and coverage. Test when a real conflict changes a course placement.
5. Re-solve counterfactuals, project grades and expose the evidence in the graph, comparisons and exports.
6. Run offline rebuild, clean setup, regression, accessibility and timing checks. Record risks and remaining unknowns.

The same typed request drives the CLI and HTTP API. The solver chooses assignments. A separate checker reconstructs their consequences from the serialized result. A completed-only audit stays independent of planned grades. For future plans, the optimizer can reassign earned credit while selecting new courses. Freezing the first feasible audit would hide faster paths.

Each milestone must leave the sample runnable. The decision log records checks and changes. An edition needs its own evidence and passing boundaries before release. Missing evidence stays visible.

## Verified checkpoints

1. The CLI, browser and independent checker agree on each of the five sample scenarios and the no-delay control. The exhaustive placement counts are 60, 6, 6, 6 and 0.
2. The current degree and core were checked against the 2026–27 program and Core IMPACTS entries. All four branches pass complete and near-miss audits. After correcting overclaimed credit and adding residence replay, 93 Python, 12 web unit and 3 browser tests passed. In the web app, choose New plan, load the complete synthetic record and change its pathway to see the gaps.
3. All eleven degrees and cores were checked individually, then independently cross-checked against the sources. The 32 passing transcripts, 11 missing-project controls and 11 grade boundaries passed. The full checkpoint ran 257 Python, 13 web unit and 4 browser tests. Choose Compare to test a summer-only year or compare 2019–20 with 2020–21. See [coverage](catalogs.md) for the exact limits. In particular, an updated advising sheet cannot approve an old course substitution.
4. The full planner, independent replay, forecast importer, section locks, shifts and travel ran together. A synthetic record of 93 individually posted hours finishes in Fall 2027 with the morning section and Spring 2028 with the hard cutoff. Try New plan → Try a 93-credit record → Class preferences. The Week tab covers the actual date exceptions. The checkpoint passed 392 Python, 95 web unit and 8 browser tests, including 100 random five-course problems and their 100 relaxed variants. See [registration evidence](registration.md) and [forecast coverage](offerings.md) for provisional entries.
5. In the 93-credit example, open CS 3305 on the Plan tab, select View dependency graph and Test a delay. The finish moves one calendar term through CS 3502 and CS 4850. Forbidding the proposed CS 4308 placement costs zero terms. Export includes both measurements. The browser suite also verified objective changes, GPA rechecks, eleven catalog rows, private save and reload, stale results, downloads and deletion. All 409 Python, 126 web unit and 13 browser tests passed with the offline rebuild and source checks.
6. A clean export of `d556d63` passed installation, the offline build and 2,716 Python, 217 web unit and 81 Chromium tests. [GitHub Actions](https://github.com/andrewc156/GradGraph/actions/runs/50412044811) also passed on Linux. Try [GradGraph on Pages](https://andrewc156.github.io/GradGraph/) or run `make demo` and follow the [walkthrough](../README.md#try-a-decision). The [engineering report](engineering.md) records the browser runs, measured response times, all eleven source replays, proof status and advising limits.
