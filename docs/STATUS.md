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
