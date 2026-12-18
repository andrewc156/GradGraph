# Reading a GPA projection

Select **GPA** to see posted grades, the grades assumed in the plan, and an all-A scenario. A preview leaves the plan unchanged. Choose **Apply grades and recheck** to test eligibility again. A course can earn quality points and still miss its degree or prerequisite minimum.

## Which hours count

GradGraph uses [KSU grading §§3.3 and 3.7](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9271) for the 2026–27 projection. The ledger shows the attempt, quality points, exclusions and earned credit. A three-hour C repeated for an A plus a separate three-hour B yields 21 points over 6 institutional hours and 27 points over 9 cumulative hours. Only 6 credits are earned. Term and institutional GPAs use the later attempt on a tie. A higher accepted transfer repeat can remove an earlier KSU grade beginning with the next KSU enrollment. External grades never add KSU quality points.

The [same-term checks](../tests/test_simultaneous_repeats.py) treat a transfer as later only when its term follows the KSU attempt. If both institutions list the same term, confirm the actual order with KSU. When two KSU attempts tie on grade and term but report different hours, the estimate uses the smaller amount and flags the decision. Row IDs and import order cannot establish which semester was later.

Under [grading §3.2](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9271), NA is a temporary never-attended mark that changes to W. [KSU's Registrar](https://campus.kennesaw.edu/current-students/registrar/faculty-resources/final-grades-attendance.php) describes the attendance check. The rule for external repeats does not specify whether NA establishes the return date. GradGraph keeps the exclusion pending when NA is the only sign of a return and asks for confirmation. It counts the expected withdrawal toward [third-attempt permission under §2.18](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270). An actual W or another KSU enrollment can establish the return date in the projection.

GPAs use integer points and hours. The display drops digits after the hundredths place, so 8 points over 3 hours gives 2.66. With zero graded hours there is no GPA. Check exclusions with the Registrar for older coursework, a lower repeat, unclear ordering, Academic Renewal or unresolved transfer credit. A lower repeat is modeled by retaining the higher grade. The published rule explicitly covers higher and equal repeats.

KSU's [exam credit guidelines](https://campus.kennesaw.edu/current-students/registrar/transfer/credit-by-exam.php) give a completed C or better priority over exam credit for the same course. When several exams cover one course, the largest credit award counts once. The [exam examples](../tests/test_exam_credit.py) include a KSU C that restores residence and a historical B minimum that still needs attention. An exam's approved minimum can establish eligibility without providing KSU quality points. Confirm how KSU treated any prior failure or audit under [§6.7.2](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=101).

A Learning Support course counts toward your scheduled load. Its grade and hours stay in the ledger and add zero GPA, residence or degree hours. [KSU §6.9](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=103) also covers STAT 0996. A failing mark can matter for satisfactory academic progress. Ask your advisor about that check. For MATH 0989 or MATH 0998, confirm the exclusion on the [older record](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=89).

Under [graduation §5.1](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273), 30 earned, non-excluded hours of KSU coursework select the institutional GPA check. Below 30, the university checks cumulative GPA. The program can also require its own cumulative minimum. Residence and total credits are separate checks. Confirm the recorded credit values before relying on a borderline result.

## Which duplicate counts

[Graduation §5.6](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273) limits equivalent credit to one award. A credit restriction alone leaves the two distinct courses in their applicable GPAs. Under **Record → Approvals**, choose **Duplicate credit** and enter the code KSU retained first. A documented decision changes the award when both courses earn credit. A pending request leaves the estimate unchanged.

GradGraph checks overlapping restrictions together. For example, [ENGR 3407](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1200) conflicts with IET 3407 and ISYE 3407 separately. The two older courses have the same title. The current note leaves their relationship unsettled. If all three are posted, check the provisional six hours with KSU. If KSU confirms that the older pair is also a duplicate, enter its decision to bring the award to three hours.

For [the reviewed pairs](../data/sources/policy.json), the estimate first respects documented choices. It then keeps the most hours permitted by the explicit restrictions. Ties favor stronger grades weighted by credits, then more KSU instruction, then the later code in alphabetical order. These tie rules are modeling choices. A matching title, a possible cross-listing or a rule printed only in a minor prompts a question. Check the [overlapping cases](../tests/test_dual_credit.py) and [decision examples](../tests/test_duplicate_credit.py).

## Record a zero-hour course

Use **0** for a published zero-hour option or an audited V with no hours. An empty cell stays in review. A zero-hour enrollment can document a return to KSU. It contributes no GPA points, earned hours or residence, and leaves earlier credit-bearing grades in place. If a course only carries zero hours, GradGraph keeps a conflicting reported amount visible and flags it for correction.

For example, [ENGR 3398](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=988) uses audit hours and has no academic credit. [IS 3397](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1184) allows zero or three credits. Use the amount on your transcript. A future noncredit commitment needs separate verification of enrollment and workload. The solver reports incomplete coverage for that case.

For IS 3397 in 2023–24 through 2026–27, each three-credit award requires 150 field hours. Enter a different **Field experience** and a reference to its evidence for each approved award. Use the same label for a retake of the same experience. Leave separate credit unchecked on a zero-hour posting. For future enrollment, add a course permission with that same label in **Specific topic** and the Career and Internship Advisor’s approval. GradGraph also checks prior IS 3100. KSU confirms the fieldwork.

## Check possible K credit

Audit and Plan show [possible K awards](../tests/test_k_credit.py) from posted coursework. Expand a question to see the course, the missing prerequisite and the policy. No question changes the credit totals, GPA, residence or registration checks. If KSU has posted an award, enter it as a separate attempt with grade K. Record which grade minimum it satisfies only when confirmed.

- [Math §§6.10–6.11](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=104) distinguish transfer credit, placement followed by successful completion, and credit by exam. Ask about MATH 1113 and 1190 after transferring in MATH 2202 at C or higher with no lower math credit. For exams, even an unsuccessful lower math attempt can matter. The screen uses lower course numbers as a conservative check and cannot determine placement.
- [English §6.12](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=106) covers ENGL 1102 transferred at C or higher with no prior ENGL 1101 equivalent attempt.
- [World Languages §6.13](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=106) covers up to nine prerequisite hours. Confirm the transfer evaluation or ask the department to verify placement and a qualifying grade in the same language.

These prompts use the 2026–27 snapshot and the course codes in Record. An existing attempt, including an audit or withdrawal, suppresses the question for that course. Check unrecorded equivalents, other institutions and the policy in effect when you attended.

## Enter a transfer elective

Use the code and amount on the [KSU transfer evaluation](https://campus.kennesaw.edu/current-students/registrar/transfer/transfer-credit.php). For example, CS 3T00 records upper division elective credit. Choose transfer or exam, confirm acceptance, identify the original course or exam and document the posted hours. That entry supplies no KSU residence or GPA points. A departmental decision can apply it to a specific degree requirement. Prerequisite clearance is separate.

The [Registrar](https://campus.kennesaw.edu/current-students/registrar/transfer/credit-by-exam.php) allows distinct awards under the same T00 code. Use a consistent label for each award. GradGraph treats differences in case, spaces and punctuation as the same label and counts repeated copies once. Check the posted credit total, particularly when a title has changed. Other numbered electives count once per code. To apply a substitution to one of several T00 awards, give it a unique topic and copy that topic into the decision.

## What the target means

The average is a threshold. The next attainable point total accounts for whole letter grades and course weights. For example, with a three-hour B posted, a target of 3.10 across six hours needs at least 10 more points. A single three-hour course can earn 9 or 12, so it takes an A.

When a repeat is involved, read both calculations.

- The institutional average uses the same counted attempts as the all-A projection. It describes the grades needed **if those attempts still count**. The cumulative calculation keeps all graded KSU attempts.
- **Repeat outcomes** recalculates the institutional exclusions after every possible letter grade. The minimum counts points on all remaining graded KSU attempts, even a grade later excluded. It is the smallest total that works in at least one distribution. That total alone cannot guarantee the target. The highest GPA uses the same grade choices and the displayed hundredth.

A variable-credit repeat can make the all-A scenario lower than the highest possible GPA. Consider a three-hour A and a three-hour F. An A on a one-hour repeat of the first course leaves 4 points over 4 institutional hours, or 1.00. If the earlier A remains in the calculation instead, it contributes 12 points over a total of 6 hours, or 2.00. Confirm how KSU treats that repeat. The comparison measures GPA only. It gives no advice to seek a lower grade.

## Verify the calculation

The [repeat calculation](../packages/planner/repeat_gpa.py) keeps the least number of projected points needed to make each attempt and grade count. Only that surviving grade can affect a later repeat. For a trial GPA in hundredths, each course contributes 100 times its quality points minus the trial value times its GPA hours. A total of zero or more passes when the denominator is positive. At a given point cost only the largest such total is needed. Ordinary courses use a set of reachable point totals. This avoids enumerating an entire degree.

The [fixed-exclusion tests](../tests/test_gpa_targets.py) and [changing-exclusion tests](../tests/test_repeat_gpa_range.py) enumerate small examples, including transfer timing, unequal weights, two retakes, grade boundaries and an empty denominator. The [registration tests](../tests/test_transfer_gpa_dates.py) check when a future enrollment can affect a later prerequisite.
