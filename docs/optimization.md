# How the elective search proves a result

The planner generates one course pool from the selected degree, the registration book, student inputs and prerequisites. A missing forecast row never removes a course from that pool. Availability and preferences can still rule out individual placements. Courses outside the registration book may change the result, so the app identifies its search scope.

## How early could a student finish?

First calculate how many hours the student would have if their fixed enrollments ended at the entered grades. Count repetitions and duplicate awards once. Every committed course uses space in its term, even if it earns nothing. Its workload plus the hours still missing from 120 give a lower bound on future enrollment. The first term where the caps can accommodate that many credits bounds the finish date.

The [credit calculation](../packages/planner/credit_bound.py) also checks each requirement on its own. It adds the hours still needed after optimistically offering every eligible posted credit to each rule. A separate combined bound uses each eligible input once. Both allow more freedom than a real allocation. The calculation takes the largest of these bounds and the deficits for total hours, upper division, residence and upper-division major residence. Adding the different deficits together could count a single class more than once. Repeating that calculation with smaller caps gives a lower bound on peak load.

For the [first-year benchmark](../scripts/benchmark.py), start with no posted credit in Spring 2027. By Spring 2029 there are five ordinary terms and two summers. Their capacity is 5 × 18 + 2 × 13 = 116 hours, short of 120. Adding Summer 2029 brings the capacity to 129. At a peak of 16, the same eight terms can hold only 5 × 16 + 3 × 13 = 119 hours. A checked 120-hour schedule finishing in Summer 2029 with a peak of 17 therefore reaches both lower bounds.

For a second example, start in Spring 2027 with no credit, a 15-hour regular cap and a 13-hour summer cap. The first eight terms include three summers, so they hold at most 114 hours. Nine terms at a peak of 13 would hold 117. A nine-term plan with 120 hours and a peak of 14 reaches all three bounds. The course search still has to demonstrate that the student can actually take every class.

Without sections or work, first try to reach those bounds using named courses. For an exact fit at the minimum raw hours, every earned hour must count once. A donor must cover its own requirement plus its carryover. A documented substitution can split its actual hours across several requirements. A waiver leaves replacement hours. Uncertain courses are allowed in this trial and carry their normal cost. The trial prefers one fewer uncertain course over every possible change in repeated hours, using the 30-hour maximum times the horizon plus one. The full search must separately prove any positive tie-break cost.

Each [documented waiver](../tests/test_waiver_hours.py) releases one requirement. Its approved hours join the free-elective total for allocation. For example, a one-hour waiver raises the flexible total from five to six. Two three-credit courses can fill this total once each, without splitting a course across rules or moving a required lab. The audit reports the original and replacement amounts separately. This assumes the replacement hours follow the free-elective eligibility rules. Check any more specific conditions with advising. Neither extra hours nor a waiver can erase a missing required course.

For the [waiver cases](../tests/test_credit_bound.py), a seven-hour science requirement still needs two four-hour sciences. A waiver of the carryover creates a replacement hour. The minimum is now 121 raw credits. A student with 97 usable credits already on the record needs at least 24 more. A schedule with three eight-hour terms under a nine-hour cap demonstrates the best finish and peak.

## How the audit breaks ties

The [allocation model](../packages/planner/allocation.py) first maximizes applied hours. Ties favor more complete requirements, more hours outside free electives, more upper-level major hours at KSU up to 21, then more hours in required courses and single-course choices. The last tie goes to the allocation consuming the fewest raw hours. An extra three-credit course for one hour of space can leave two hours unused.

Each step multiplies the previous score by one more than the range of the next score, then adds the new value. The factors for degree hours and major residence are 121 and 22. Ten extra hours in a later criterion can never compensate for losing an hour in an earlier one. The planner recalculates the allocation when it selects future courses.

## Why an extra course appears

Start with a course outside the degree allocation. Remove its attempt, then test every alternative of each affected prerequisite. If another route still works, the course cannot count that prerequisite as its reason. For a standing requirement, compare the earlier earned hours with and without the attempt. A three-hour repeat of a two-hour award adds only one hour if the new award replaces the old one.

A chain of necessary prerequisites must lead to a real goal. [Increasing ranks](../packages/planner/predicates.py) prevent two simultaneous courses from justifying each other. A minimum load can add a course to a required term. It cannot create a term by itself. The [independent checker](../packages/planner/plan_check.py) repeats these tests against serialized attempts, including for plans stopped by a time limit. The [small timetable search](../tests/test_plan_objectives.py) enumerates 5,760 combinations of sections and checks each objective in priority order.

## How to check a balanced ledger

Run `make stress-audits` for the [credit replay tests](../tests/test_audit_integrity.py). They start with the 32 [hand-built degree records](../fixtures/transcripts.py). Each exchange swaps two courses with the same number of applied hours, keeping the hours in both slots unchanged. At least one course falls outside the receiving list. A check that only adds up credits would accept every exchange.

The same run changes allocation pins, authorities, individual totals and the grades behind each carryover. For each carryover or free elective waiver, it recomputes the audit and then removes the waiver while leaving the allocation in place. The ordinary test run samples the exchanges for each pathway and covers both carryovers. These are checks on the validity of an assignment. They do not prove optimality.

## A bound for a large pool

Each course in a plan must be a real option. To avoid searching hundreds of interchangeable choices on every request, the solver can first ask how well a plan could do with fewer restrictions on unrequested free electives.

1. Keep each named degree option, upper-level CS course, directed study, student choice, record entry, decision input, section and linked component. Keep every branch of their prerequisite trees. Include a few ordinary courses of each size and level to help find a concrete plan early.
2. Group the remaining options by credit value. In each term, integer counts represent possible additional courses. A term requiring sections gets no such courses because every imported section already has its own variable. Each count consumes the original number of hours. Without a positive forecast for that size, the model charges for uncertainty or disallows the count when unknowns are off.
3. Only free or replacement hours can use the grouped credit. Their combined use cannot exceed the grouped enrollment. The bound optimistically allows these hours to count toward upper-level, residence, prior credit and total-hour thresholds. The major and major residence still require named courses. With a positive count, the bound also relaxes prior GPA and course justification because the omitted identities may affect either.
4. Return a plan only with **all grouped counts zero**. If a better vector uses grouped credit, try to match each proven objective with real courses. After an interruption, leave unproved objectives free. If this fails, run the full model within the remaining time. A timeout cannot prove infeasibility.

For up to 450 candidate attempts, the solver starts with the full list. This threshold changes search order only. The [bound tests](../tests/test_elective_bound.py) exercise both searches.

## Why the bound works

Take any feasible full plan. Leave all named placements unchanged. For each remaining course, increment its term and credit-size count. No removed course is an input to a named requirement, an approval, a selected section or a retained prerequisite by course code. It has no section, grade exception or repeat in the record. The mapping preserves term loads, active terms, finish, work and meetings. It preserves enough free credit and can only increase the allowed prior, resident and upper-level credit. Forecast uncertainty can only decrease. The resulting objective vector is at least as good in lexicographic order. Therefore an infeasible relaxation proves full infeasibility, and a concrete plan achieving the relaxed optimum proves the full optimum.

With all counts zero, the original GPA, support, allocation and registration constraints apply to every chosen course. Leaving the other optional variables at zero gives a full solution. The independent checker then replays the serialized plan. For a time-limited plan, only the leading goals it meets at proven values carry an optimality claim.

A later search can reach a better score using grouped credit and run out of time trying to realize it. The planner keeps the best earlier named plan. For example, the bound might finish in one term using three credits while a real course needs four. If one term is proved, that part still holds. The returned plan reports four credits, a lower bound of three and no proof for later tie breaks.

The [elective tests](../tests/test_elective_bound.py) compare exhaustive placements, the full solve and this bound across all three objectives. They also cover missing prerequisites, real alternatives, GPA and prior credit. The [objective tests](../tests/test_objective_search.py) add timed sections and work. The [marginal credit tests](../tests/test_marginal_hours.py) check when extra enrollment is justified.


## Recheck a time limit

Each [stress case](benchmarks/stress.json) has a fixed seed, catalog, pathway and change to the transcript or constraints. Run `make stress` for the complete sweep. The solver can return a valid plan before it proves the best score. A longer limit may settle the proof. It cannot supply missing course equivalences.

The [longer run](benchmarks/recheck.json) covers all 22 cases that lacked an optimal plan in the release sweep. To compare the original status, the recorded 15-second result and a new run, use the following command from the repository root.

```sh
uv run python - <<'PY'
import json
from pathlib import Path
from packages.planner.plan_check import check_plan
from packages.planner.solve import solve_plan
from scripts.stress_plans import problem

for row in json.loads(Path("docs/benchmarks/recheck.json").read_text()):
    request = problem(row["case"])
    request.settings.time_limit = 15
    plan = solve_plan(request, repairs=False)
    if plan.validated:
        assert not check_plan(request, plan.model_dump(mode="json"))
    else:
        assert not plan.finish and not plan.assignments
    print(row["case"], row["original"], row["at_15s"], plan.status, plan.finish)
PY
```
