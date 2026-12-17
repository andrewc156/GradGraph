# GradGraph | Kennesaw State Computer Science degree optimizer

**Move one class. See what changes.**

You are the lead engineer building GradGraph, an independent planning app for Kennesaw State University's B.S. in Computer Science. Build a working, tested web application in the supplied repository. The core experience is a student moving a course, seeing every consequence through graduation, and comparing alternatives that fit real life.

Start with the six-course example below. Then deliver the full degree audit, catalog comparison, section scheduler, and projections in the milestones that follow. This whole file is your implementation brief. If supplied, read `GradGraph_KSU_Catalogs.json` alongside it. All eleven edition links also appear in this document so you can work from this prompt alone.

## 1. The first demo must answer a real question

> “Can I finish by Fall 2027, keep ten hours of work on the Marietta campus, and avoid morning classes? What if I wait until summer to take Data Structures?”

Make **Try a sample student** open a filled-in planner immediately. The student sees a multi-term plan, a weekly view for the next term, and an explanation of the projected finish. Selecting **Move CS 3305 to summer** creates an editable comparison without overwriting the original. Highlight only the changed courses and show the dependency that moved the finish date. Let the student restore the original in one click.

### A deterministic acceptance example

This is synthetic test data. The meeting times, offerings, and incomplete degree record here are deliberately controlled. Never present them as KSU sections or use this shortcut to authorize a real audit.

- Use four ordered terms, Spring 2027, Summer 2027, Fall 2027 and Spring 2028. Set hard credit caps of 9, 6, 9 and 9. No minimum. Summer is optional.
- Exactly six three-credit courses remain. For this reduced test, mark the other 102 hours and all external gates satisfied, including CS 3503, SWE 3313 and the prerequisites for CS 3305. Use explicit synthetic rules for this test. A full-profile test must account for every credit individually.
- All six are offered in all four test terms except CS 4850, which is unavailable in summer. CS 3502, CS 4306 and CS 4308 need earlier CS 3305. CS 4504 needs earlier CS 3305 and prior or concurrent CS 3502. CS 4850 needs earlier CS 3502. Already-satisfied dependencies stay visible.
- Provide two synthetic Spring 2027 sections of CS 3305. One meets Monday and Wednesday from 09:00 to 10:15. The other meets Tuesday and Thursday from 13:00 to 14:15. Both are in Marietta. Fixed work is Tuesday and Thursday from 12:00 to 17:00 in Marietta. Before 10:00 is a soft penalty initially.
- Use only course-level timing in later terms. Keep those terms visibly conditional. Assume acceptable grades. Only Spring 2027 has section data in this example.

| Scenario | Expected finish in the test | Evidence to show |
|---|---|---|
| Allow summer and prefer late starts | Fall 2027 | Pick the 09:00 section. The afternoon option conflicts with work. |
| Require starts at 10:00 or later, retain work | Spring 2028 | Both spring sections fail. Move CS 3305 to summer, CS 3502 to fall and CS 4850 to spring. |
| Keep the original preferences, pin CS 3305 to Summer 2027 | Spring 2028 | A three-course sequence needs three distinct terms starting in summer. |
| Disable summer and retain soft mornings | Spring 2028 | CS 3502 first becomes possible in fall. |
| Require Fall 2027 completion and hard late starts with fixed work | No feasible plan under these inputs | Re-solve with the morning preference softened. Show the restored finish without changing the saved plan. |

One valid baseline has CS 3305 in spring, CS 3502 and CS 4504 in summer, then CS 4306, CS 4308 and CS 4850 in fall. Other tied allocations are acceptable. The explanation should sound like this.

> Moving Data Structures to summer pushes Operating Systems to fall. Senior Project needs Operating Systems completed first, so the earliest finish in this example becomes Spring 2028. Keeping the Monday/Wednesday morning section preserves Fall 2027.

Produce that explanation from the solved plans and rule IDs. A hard-coded answer fails this milestone. An exhaustive check of the six labeled course placements yields 60 feasible baseline assignments in the four-term horizon, six under hard late starts, six with Data Structures pinned to summer, six with summer disabled, and zero under the final combination. Count feasible term assignments before ranking them, ignoring section and internal solver variables. As a control, move only CS 4306 from fall into an available summer slot in a variant with a nine-hour summer cap. The finish should stay in fall. This guards against calling every course a bottleneck.

## 2. Product boundaries and technical choices

Build for one university and one undergraduate degree, with **eleven distinct catalog editions** from 2016–17 through 2026–27 inclusive. Support every pathway actually present in each edition. The starting point for a real student is the catalog year shown on their audit. Keep other years available for comparison. Never silently switch a student's catalog.

Use this stack for an empty repo. Preserve a sound existing stack if it satisfies the same tests.

- **Python, FastAPI and Pydantic** for an API and a reusable, typed planning library with a CLI.
- **OR-Tools CP-SAT** for constrained decisions. Use NetworkX for graph traversal and explanations. A graph drawing alone cannot resolve elective allocation, alternative prerequisites and meeting times.
- **React, TypeScript and Vite** for the app. Use a graph library such as React Flow for interactive dependencies. Maintain an equivalent keyboard-accessible list.
- **Versioned JSON or YAML** for academic rules, validated at import. SQLite is sufficient for normalized public catalog and section snapshots. Use a separate local store for optional saved plans.
- **pytest, property-based tests, Vitest and Playwright** for independent validation, UI behavior and end-to-end tests. Pin dependencies with lockfiles. No paid services or LLM key required.

Keep the solver independent of HTTP, the database and the UI. A single request must be reproducible from its data versions, inputs, objective settings, solver version and seed. Do not make runtime academic decisions with generated text.

### Scope discipline

Ship the small example first and keep it runnable through every milestone. The full release requires all eleven editions. Support manual entry and reviewed CSV import before document parsing. Leave multi-major planning, other universities, automatic transcript OCR, account integrations, live seat alerts and instructor ratings for later. Never collect KSU credentials, automate registration or file a catalog change.

## 3. Build the catalog library

The source inventory below was assembled on December 17, 2026. Use it to find and verify rules. It is a set of entry points and regression checks. It does not contain a full executable audit. Preserve the fixed eleven years when a new edition appears.

| Edition | BSCS requirements | General education | Policy index | Check against the original |
|---|---|---|---|---|
| 2016-2017 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3354&returnto=2354) | [Core](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3434) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=29&navoid=2345) | Look for CS 1301, 1302, 3304, 3501 and 4305. CS 4472 is in the major elective list. Preserve the upper-level math choice. |
| 2017-2018 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=34&poid=3897&returnto=2697) | [Core](https://catalog.kennesaw.edu/preview_program.php?catoid=34&poid=3977) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=34&navoid=2688) | The older CS course sequence remains. Check the 12-hour major elective list independently. CS 4472 is absent from this list. |
| 2018-2019 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=38&poid=4678&returnto=3040) | [Core](https://catalog.kennesaw.edu/preview_program.php?catoid=38&poid=4757) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=38&navoid=3032) | Check CSE 1321 and 1322 with labs, the B admission rule for 1322 and its lab, CS 3305L, CS 3503L and SWE 3313. |
| 2019-2020 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=44&poid=5173&returnto=3189) | [Core](https://catalog.kennesaw.edu/preview_program.php?catoid=44&poid=5249) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=44&navoid=3181) | Check science sequence and carryover to Area F, separate upper CS labs, MATH 3332 and the CS 4504 or CS 4720 choice. Prevent reuse of that choice as an elective. |
| 2020-2021 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=51&poid=5943&returnto=3722) | [Core](https://catalog.kennesaw.edu/preview_program.php?catoid=51&poid=6018) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=51&navoid=3714) | Check the 40-hour major core, MATH 2332, 15 hours of major electives or a concentration and introductory programming progression. |
| 2021-2022 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=54&poid=6193&returnto=3995) | [Core](https://catalog.kennesaw.edu/preview_program.php?catoid=54&poid=6268) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=54&navoid=3985) | Check STAT 2332, the Area D math and science rules and the separate concentration choices. Do not infer an equivalency from the shared number 2332. |
| 2022-2023 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=60&poid=6727&returnto=4533) | [Core](https://catalog.kennesaw.edu/content.php?catoid=60&navoid=4670) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=60&navoid=4510) | Area D1 specifies MATH 1190 or higher. Check Area A2 separately. Programming progression and the 15-hour choice are separate rules. |
| 2023-2024 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=68&poid=8282&returnto=5468) | [Core](https://catalog.kennesaw.edu/content.php?catoid=68&navoid=5466) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=68&navoid=5849) | Area D1 specifies MATH 1179 or higher. Check the distinct Area A2 condition. Retain the Areas A through E framework. |
| 2024-2025 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=72&poid=9573&returnto=6894) | [Core](https://catalog.kennesaw.edu/content.php?catoid=72&navoid=6731) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=72&navoid=6885) | Check Core IMPACTS, the two one-hour carryovers and the published B progression condition. Compare the ethics course prefix across sources. |
| 2025-2026 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=79&poid=10777&returnto=8280) | [Core](https://catalog.kennesaw.edu/content.php?catoid=79&navoid=8105) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=79&navoid=8259) | Check B progression and field-of-study language for all four programming components. AI concentration uses CS-prefixed courses. |
| 2026-2027 | [Degree](https://catalog.kennesaw.edu/preview_program.php?catoid=84&poid=11680&returnto=9371) | [Core](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9311) | [Policies](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9340) | Check the removal of the special B wording from the program page against current graduation and prerequisite rules. AI concentration uses AI-prefixed courses. |

Use the [catalog archive](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9307), [Academic Affairs archive](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/archived-catalogs.php) and [CCSE curriculum sheets](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/curriculum-sheets.php) as navigation and cross-checks. The companion JSON includes PDF locations where available. Follow the official degree entry and its linked general education, course and policy pages. Curriculum sheets and suggested maps can help identify inconsistencies. Do not let an advising sheet overwrite an applicable catalog rule.

### Separate three effective dates

1. **Course requirements** belong to the student's selected degree catalog, including general education, major blocks, course choices and published progression requirements. Preserve the original language and any documented later change in separate records.
2. **Registration eligibility** comes from rules effective when the class will be taken. Check current prerequisites, minimum grades, linked components, restrictions, permissions and equivalencies. For a future unpublished term, show the assumption that current rules persist.
3. **Graduation checks** use policies effective at graduation. When future rules are unknown, display the date of the policy used for projection. Historical reconstruction may use historical policies only in a separately labeled mode.

Use [graduation policy §5.4](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273) to screen possible catalog years. Collect a minimal enrollment timeline, academic years attended, major changes, readmission or reinstatement, and any documented exceptions. Map an academic year to fall, then spring, then summer. A student enrolled only in Spring 2027 is attending during 2026–27.

Track continuous attendance by academic year, including a summer-only year. Limit ordinary candidates to editions in effect during a qualifying continuous period, with the major change or readmission bounds applied. Check program status. When the timeline is incomplete or an exception is unclear, request review. Do not present an earlier year as selectable just because it gives a faster finish. Offer four distinct labels, **Current record**, **Potentially eligible**, **Needs confirmation**, and **Hypothetical only**. Keep the catalog on record visible even when inputs conflict. A scenario changes only a copy.

### Import and review

- Give each year its own immutable version and source ledger. Validate the year displayed, undergraduate level, institution, BSCS title and 120-hour total. Accept punctuation differences. Reject Applied Computer Science, the minor, graduate degrees, redirects to another edition and generic home pages.
- Read nested headings, lists, AND/OR connectors, footnotes, linked course details, exclusions and hour counts. Capture the page location for each rule. Where automatic extraction fails, support a hand-authored, schema-validated rule with a source and a test. Permit local HTML, PDF and structured-data imports. Respect published access restrictions. Cache public data and avoid re-fetching identical pages.
- Track `source_id, url, edition, locator, retrieved_at, content_hash, effective_from, effective_until, review_state`. Record conflicting evidence and its resolution. Never invent a retrieval date, reviewer or override. A changed source creates a new candidate revision and a readable diff.
- Generate a coverage matrix by edition for general education, field, major, electives, grade rules, prerequisites, equivalents, graduation policies and offerings. Show what is partial. Keep a missing edition visible with its source link and a clear explanation. Never substitute a different year's requirements or fill missing rows with invented data.
- Store old and new course codes independently. A shared title or number is a lead for review. A documented substitution might satisfy a degree slot without satisfying a registration prerequisite. Model equivalence direction, validity dates, scope, credit value, topic and evidence. Support one-to-many replacements such as a lecture becoming a lecture and a lab.
- Add a human-readable change report for adjacent years with added/removed courses, changes to credits or thresholds, retired labs, prefix changes, concentration options, science sequencing and general education. Distinguish a confirmed replacement from an unconfirmed similar course.

## 4. KSU rules to encode and test

Use the links above for independently reviewed details. Treat the following as checks against the implementation. Apply the year-specific meaning of each bucket.

| Catalog years | General education | Field | Major | Additional | Major electives or concentration | Free | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2016–17 through 2019–20 | 42 | 18 | 31 | 12 | 12 | 5 | 120 |
| 2020–21 through 2023–24 | 42 | 18 | 40 | — | 15 | 5 | 120 |
| 2024–25 through 2026–27 | 42 | 18 | 40 | — | 15 | 5 | 120 |

The shared totals hide different requirements. Earlier editions have a separate upper-level math choice, named elective lists and differing programming sequences. Model Areas A–E and Area F in the older editions. Keep the general education change to Core IMPACTS in 2024–25 separate from the major redesign in 2020–21. Never reuse a list across editions without comparing it.

### Worked 2026–27 baseline

Start with the [BSCS entry](https://catalog.kennesaw.edu/preview_program.php?catoid=84&poid=11680&returnto=9371) and [Core IMPACTS](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9311). Store requirements as data. The current edition gives the following audit structure.

- **Core IMPACTS, 42.** Allocate I 5, M 3, P 6, A 6, C 6, T 10 and S 6. Model the subgroups and their approved lists, including the separate writing, humanities, fine arts, world history, social science and lab components. The CS guidance favors MATH 1113 or higher for M, MATH 1179 or higher for applied math, and two four-hour lab sciences. Keep recommendations distinct from requirements. Check the biology, chemistry and physics options against the program page. Enforce the PHYS 1111/2211 and 1112/2212 exclusions with corresponding labs. Verify any combined K course or legacy equivalent.
- **Field, 18.** Both CSE 1321 and CSE 1322 have a three-hour lecture and a separately recorded one-hour lab. Add MATH 2202 (4), MATH 2345 (3) and TCOM 2010 (3). The [CCSE registration guide](https://campus.kennesaw.edu/colleges-departments/ccse/first-year-experience/registration.php) explains first-attempt pairing and repeat/transfer exceptions.
- **Major, 40.** Twelve three-hour courses are CS 3305, CS 3503, CS 3502, SWE 3313, CS 3410, CS 4306, CS 3622, CS 4504, CS 4308, CS 4850, STAT 2332 and MATH 3260. CSE 3801 adds two hours. That makes 38 directly enrolled hours. Allocate the two allowed one-hour carryovers from qualifying applied math and science coursework. Confirm the actual surplus exists. Never award two fictitious hours or require 122 hours through duplication.
- **Major electives or one concentration, 15.** Implement the branches below. A required major course cannot also supply elective credit unless a governing rule explicitly permits it.
- **Free electives, 5.** Use eligible 1000–4000 level credit. Do not treat the parent University Electives heading and the nested Free Electives heading as separate five-hour blocks. A student may exceed 120 when their courses do not divide neatly into the remaining credits.

| 2026–27 branch | Required work | Choices |
|---|---|---|
| General electives | At least 9 hours of eligible CS 3000–4000 coursework | Reach 15 with more eligible CS or up to 6 hours from SWE 3633, SWE 3643, SWE 3683, SWE 4633 and CSE 4983 |
| Artificial Intelligence | AI 3642, AI 4267, AI 4732, AI 4742 | 3 hours from AI 4277 or the special options below |
| Data Science | CS 4265, CS 4412, CS 4422, CS 4522 | 3 hours from CS 4524, CS 4722 or the special options below |
| Cyber and Network Security | CS 3626, CS 4612, CS 4622, CS 4626 | 3 hours from IT 4823, IT 4833, IT 4843, IT 4853, IT 4883 or the special options below |

Special options listed for these concentrations include CS 4491, CS 4492 and CSE 4983. Encode the exact topic qualifiers for each entry and any course permissions. Capture the specific topic, earned hours and approval where relevant. Avoid applying the general elective CS-prefix quota to the AI concentration. Preserve older CS-prefixed AI requirements separately. Verify any later equivalency before satisfying those requirements with AI-prefixed sections.

### Enrollment rules and prerequisite logic

Start from the [registration policies, especially §§2.8 and 2.18](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270). The 2026–27 default prerequisite minimum is C unless a course specifies otherwise. Strict prerequisites must be earlier. Concurrent prerequisites may be earlier or simultaneous. True corequisites require the same term. Keep lecture/lab registration exceptions explicit.

The following compact expressions are starting tests for the 2026–27 course details. `prior` means successfully completed earlier. `by` permits concurrent enrollment. Qualifying prior credit and documented exceptions are evaluated separately.

```text
CSE 1322  = prior(CSE 1321 AND CSE 1321L)
            AND by(CSE 1322L)
            AND by(MATH 1113 OR MATH 1190 OR MATH 1179 OR MATH 2202)
MATH 2202 = prior(MATH 1190 OR (MATH 1179 AND MATH 1189))
CS 3305   = prior((MATH 2345 OR CSE 2300)
            AND ((CSE 1322 AND CSE 1322L) OR MTRE 2710[B] OR CPE 3000[B]))
CS 3503   = prior(CSE 1322 AND CSE 1322L)
CS 3410   = prior(CSE 1322 AND CSE 1322L)
SWE 3313  = prior(CSE 1322 AND CSE 1322L)
CS 3502   = prior(CS 3305 AND CS 3503)
CS 4308   = prior(CS 3305 AND CS 3503)
CS 4504   = prior(CS 3305 AND CS 3503) AND by(CS 3502)
CS 4850   = prior(CS 3502 AND SWE 3313)
```

Read the other course entries too, including electives, science, math, linked labs and preparatory courses. Preserve the grouping of each expression. A student who qualifies for CS 3305 through an alternate prerequisite might still owe MATH 2345 for the degree. Surface both facts.

**Programming regression case.** The 2025–26 BSCS entry explicitly specifies B grades across the four programming components. The 2026–27 entry omits that special progression wording. The latter's general graduation and prerequisite rules supply C where no higher condition exists. Track the as-published grade requirement, the currently effective progression policy, and permission to register separately. If later guidance changes treatment for earlier cohorts, apply it only within its documented scope. A student-specific exception can fix one audit without changing the entire catalog. Avoid telling someone to retake a course solely because a historical worksheet differs from a current audit.

### Graduation and academic records

For a 2026–27 policy snapshot, implement [graduation §§5.1–5.6, 5.9 and 5.11](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273), [grading §§3.3 and 3.7](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9271), [legislative requirements](https://campus.kennesaw.edu/current-students/registrar/student-resources/academic-records/legislative-requirements.php) and [Degree Works guidance](https://campus.kennesaw.edu/current-students/registrar/student-resources/academic-records/degree-works.php).

- Track at least 39 upper-division hours overall, at least 21 upper-division major hours at KSU and 25% of required hours through KSU instruction, which gives 30 for a 120-hour degree. Test all three independently. Transfer, examination and other excluded credits cannot satisfy KSU residence.
- Track the C minimum for ENGL 1101 and ENGL 1102 and the applicable major and field rules. Check the program's free-elective D threshold and cumulative-GPA language independently of the university graduation rule. The general 2.00 GPA check uses institutional GPA with at least 30 qualifying non-excluded KSU hours and cumulative GPA below that hour threshold. Display the actual branch and flag unresolved conflicts.
- Track four separate legislative items for U.S. and Georgia history and constitutions. A transferred course may fill the course slot while leaving a state component outstanding. Passing an exemption exam must not generate course hours. Keep pending I, IP and NR grades and non-course steps visible.
- Default ordinary fall/spring maximum to 18 and summer to 13 unless a lower applicable restriction or documented overload applies. Student preferences can lower these numbers. Check permission before a third attempt, including applicable withdrawals. Separate courses approved for repeatable credit.
- Store every attempt. Compute GPA from exact quality points and applicable GPA hours and truncate to two decimal places for the current policy. Keep full precision internally. Show no GPA when the denominator is zero. Apply institutional repeat rules and retain all GPA-bearing KSU attempts in cumulative GPA. Account for ties, timing of a higher external repeat and unresolved repeats. External grades do not add KSU quality points. Represent non-letter grade codes with their own credit, eligibility and GPA flags.
- Provide optional grade-by-course scenarios, an all-A upper projection for the selected remaining plan, and the average needed for a target GPA. Recompute exclusions when modeling a repeat. Keep projected GPA separate from posted GPA. A below-threshold grade must trigger a new eligibility check. Only show major GPA if its definition and course inclusion rules are supported. Label any independent estimate clearly.

## 5. Design the audit engine before the planner

The student can start from scratch, choose a sample, paste one course per line or import a CSV. Provide a template with `course,term,credits,grade,origin,status,topic`. Preserve suffixes like L and K. Normalize case and spacing. Preview ambiguous matches and invalid rows for correction before applying changes. Use synthetic records in the repo and automated tests.

| Entity | Information the implementation needs |
|---|---|
| Program edition | Institution, program, year, revision, approved pathways, source references, rules and coverage |
| Course version | Stable identity, displayed code, title, effective period, allowed credits, level, duplicate group, repeatability and section restrictions |
| Attempt | ID, original course and institution type, accepted KSU credit if known, term, grade, hours, status, resident flag and supporting evidence |
| Rule | Stable ID, operator, children, eligibility filter, minimum grade, minimum or maximum hours, count, timing, scope and source |
| Allocation | Attempt ID, consuming requirement, applied hours, surplus, reason and explicit shared-credit authorization if applicable |
| Exception | Degree substitution, prerequisite override, waiver, transfer equivalence or overload, with individual scope, evidence, status and expiration |
| Offering and section | Course, term, source date, completeness, campus, modality, part of term, CRN, capacity status, links and all meeting intervals |
| Scenario | Parent plan, timeline, selected year and branch, student constraints, grade assumptions, locks, objective order, horizon and data revisions |
| Result | Assignments, term loads, allocated credits, alternatives, verification status, warnings, conflict evidence, solver bounds and provenance |

Implement typed rule operators such as `all_of`, `any_of`, `choose_n`, `credits_from`, `at_most_credits`, `course`, `sequence`, `minimum_grade`, `prior`, `prior_or_same`, `same_term`, `permission`, `exclusion`, `residency` and `carryover`. Use stable IDs rather than matching prose. This example shows how to represent the enrollment conditions for CS 4504.

```json
{
  "id": "ksu.2026-27.cs4504.enrollment",
  "operator": "all_of",
  "children": [
    {"operator": "prior", "course": "CS 3305", "minimum_grade": "C"},
    {"operator": "prior", "course": "CS 3503", "minimum_grade": "C"},
    {"operator": "prior_or_same", "course": "CS 3502", "minimum_grade": "C"}
  ],
  "source_ids": ["bscs_2026_27.cs4504_details", "registration_2026_27.section_2_8"]
}
```

### Audit invariants

1. Keep distinct totals for attempted hours, earned hours, hours applied to this degree, GPA hours, resident hours and remaining requirements. Do not calculate the entire degree audit as 120 minus earned hours.
2. Model consuming buckets and overlapping checks separately. A three-hour CS class can simultaneously satisfy an upper-division minimum and a residence check while contributing only three earned hours. Cap consumed allocations by real credit. Permit splitting only under a supported rule such as carryover.
3. Match credits across the entire degree at once. A broadly eligible course should stay available for a narrow slot when another course can fill the broad one. Keep course choices atomic unless divisible by policy. Store the reason for each unused credit.
4. Evaluate a completed-only audit first. Add an explicitly conditional view for in-progress and future courses. Keep incomplete evidence in a third state. Missing transfer articulation is different from a failing grade. A waiver can remove a requirement without creating credit.
5. Re-evaluate allocations jointly with future enrollment. The current best allocation need not be frozen if a different valid allocation shortens the plan. Let users pin an allocation and see any effect on completion.
6. Keep non-course requirements visible alongside semester planning. Report **coursework projected complete** separately from **graduation checks outstanding**. Never certify official graduation or enrollment eligibility.

## 6. Model offerings and real weeks

Use [KSU course forecasts](https://campus.kennesaw.edu/current-students/academics/academic-advising/resources/course-forecasts-1.php) for longer-range planning. Use the [Registrar's Schedule of Classes](https://campus.kennesaw.edu/current-students/registrar/registration/) for specific sections. Read published data only through permitted access. Provide a local CSV or JSON section import and a dated offline fixture from the start. No undocumented endpoint should be required for the demo.

**Availability.** Keep distinct states for scheduled, forecast, not expected, unknown and user-assumed. Record coverage for each subject and term. A partial import is never proof of no offering. Within a complete KSU forecast, apply its legend to absent rows and dashes. A current published section takes precedence over a forecast. Distinguish full coverage from a single imported course. Never extrapolate fall/spring patterns without labeling the assumption.

**Formats.** In the forecast, F means in person, H means hybrid, O(S) means synchronous online, O(A) means asynchronous online, O is online with timing unspecified, `*` is an unknown format and a dash means not currently expected. Map codes separately for every source. An unknown online format or TBA time cannot establish that a section fits work. In the December 2026 forecast snapshot, CS 4850 has no expected Summer 2027 offering. Use a frozen test snapshot and show updated information when a later schedule supersedes it.

**Meetings.** Use America/New_York local dates and minutes. Retain recurring weekdays, exact start/end dates, exceptions, arranged components, and multiple meetings. Compare actual shared dates and half-open time intervals. Handle short sessions, evening classes, synchronous online meetings and required hybrid visits. Truly asynchronous work has no meeting collision. Do not assume that it has zero workload.

**Travel and work.** Let the student set a travel buffer between Kennesaw and Marietta, a local transition buffer and whether travel constraints are hard. Use user-provided estimates. Check all applicable classes and fixed work shifts. Account for online meetings between physical commitments so time spent in an online class cannot also be spent commuting. Show campus changes and minutes of gaps separately.

**Flexible work.** In addition to fixed unavailability, allow a target such as 10 hours at Marietta during weekday afternoons, with earliest start, latest end, minimum shift, maximum shift, and maximum days. Build feasible shift choices on a configurable time grid, enforce non-overlap and travel, and minimize extra trips. Show actual proposed shifts. A sum of tiny timetable gaps does not prove a viable job schedule.

**Sections.** Pick all required lecture and lab components, respecting section compatibility and documented exceptions. Keep open, waitlisted, full, closed, canceled, permission-only and unknown distinct. When a paired registration requires matched statuses, reject mixed open/waitlist pairs. Show waitlist-only plans as conditional. Record the snapshot date and avoid promising seats. A possible registration conflict is a warning even if the degree rules are satisfied.

## 7. Solve the plan

Start with an ordered time horizon, configurable by the student. For future-only planning, start after known completed work and fix any in-progress commitments. Keep skipped semesters in the calendar so that a disabled summer still advances time.

### Decision variables and hard constraints

- Let `x[c,t]` mean that an attempt for course c is selected in term t. Use attempt slots for legitimate repeats and topic-specific identities. Constrain non-repeatable credits, duplicates and combinations of equivalent courses. Carry actual selected credits for variable-hour courses.
- Let `a[i,r]` represent application of item i to degree requirement r. For credit rules use bounded integer hours with a common exact unit. Link allocations to earned or selected items. Introduce Boolean branch selectors for alternatives. Enforce course counts and hours separately.
- Encode prerequisite expression trees with reified Boolean conditions and preservation of nested AND/OR. A strict predecessor of term t must be accepted history or a qualifying attempt in an earlier term. Apply same-term exceptions precisely. Check restrictive cycles separately from permitted corequisite groups.
- For known sections, select compatible bundles. Each selected course component must be covered exactly once by the selected bundles containing it. Exclude pairs that conflict in meeting time, location, travel, fixed blocks or section links. Solve enrollment and sections together so a conflict can change the degree path.
- In an explicit strict section mode, require verified timing and availability for the target term. In a course-only or exploratory mode, allow clearly flagged unknowns. Separate solver feasibility from data coverage. Never claim a fully verified week from course-level forecasts.
- Apply term caps, active-term minima if requested, summer rules, locks, exclusions, residence and level requirements. Generate candidate courses from all eligible options plus their prerequisite closure. Keep prerequisites that add hours beyond the degree. Report any search-space pruning that limits a claim of optimality.
- Never schedule unnecessary filler to improve a score. A selected course must have a reason such as an unmet requirement, prerequisite, authorized repeat, minimum-load goal or explicit user request.

### Objectives and comparison

Use lexicographic priority. For the default **Earliest finish** profile, first minimize the last required calendar term, then extra credits, then violations of soft student preferences, then workload imbalance and timetable gaps. For **Balanced** prioritize a manageable peak load within a user-approved deadline. For **Fewer trips** minimize distinct campus days and cross-campus travel subject to the same deadline. Explain each tradeoff in units the student understands.

Only freeze an earlier objective after proving optimality. On timeout, retain the best valid incumbent and report its bound and time limit. Mark a feasible incumbent **Best plan found**. Label optimal results **Earliest under these assumptions** only when justified. Distinguish no feasible plan inside the horizon, incomplete data, invalid input, time limit without a result, and solver failure.

For alternatives, rerun with specific changed objectives or constraints, remove duplicate plans, and show differences in calendar terms, hours, summer enrollment, meeting days and work shifts. Do not present a worse finish without stating which preference it buys.

### Explain every material result

- For **Why this term?**, show the satisfied prerequisite chain and offering evidence. To label a course a bottleneck, forbid its proposed placement or delay it one term and solve again with the same assumptions. Show the measured delta, including zero. Graph centrality alone does not establish delay.
- For **Why not this course?**, list the first unmet predicates and any qualifying alternatives. Provide the relevant catalog link, source year, and grade or timing needed.
- For a failed plan, label user constraints with assumption literals where supported. Return a sufficient conflict set, without claiming minimality unless established. Check proposed fixes by re-solving. Never relax academic rules or silently remove a hard constraint.
- For an unverified course replacement, show the exact question to take to advising. A hypothetical substitution must remain distinguishable from documented approval.
- Independently validate the returned plan from its serialized assignments. Recompute all prerequisites, allocations, credits, term limits, section links, timing, work and travel without calling the solver's constraint builder. If validation fails, suppress the recommendation and produce a reproducible diagnostic without private data.

## 8. Build the interface around decisions

Use **GradGraph** as the wordmark. A small branching course graph that joins at a final filled node can form the mark. Use charcoal ink, an off-white canvas and restrained gold accents. Use readable typography, clear focus states, and icons or text alongside every status color. No KSU seals or implied endorsement. Put the interactive sample within one action of opening the app.

### Student workflow

1. **Start.** Choose sample, new plan or local import. Select catalog on record, pathway and first planning term. Ask only for inputs that change the result. Make missing information easy to revisit.
2. **Record.** Search by code or title, paste courses, record transfer or exam credit and edit attempts. A row expands to show GPA treatment, credit use, and any unresolved match. Include undo.
3. **Audit.** Show applied hours out of the degree minimum with earned, in-progress and unallocated hours separately. Expand a requirement to see courses that satisfy it, alternatives, missing grades, source links and assumptions.
4. **Plan.** Use a compact header with projected finish, earliest blocking decision, remaining hours and evidence status. Put constraints in an editable side panel, terms in chronological columns and course evidence in a detail drawer. Each card needs code, short title, hours, applied requirement and offering status. Show summer columns when used or requested. Give every drag action a keyboard-accessible Move menu.
5. **Week.** Show meetings and work blocks on one calendar with text alternatives. Flag travel windows, linked labs, TBA sections and asynchronous courses. Let the student lock a section and recompute.
6. **Graph.** Default to the selected course's immediate predecessors and successors. Expand the full dependency graph on demand. Display OR groups as alternatives, concurrency with a distinct line style, and the actual critical chain after re-solving. Never render a wall of edges on first load.
7. **Compare.** Freeze the baseline and change one variable at a time. Show a table of all eleven editions, including eligibility status, coverage, hours gained or lost, finish, unresolved courses and missing approvals. Selecting two rows reveals which exact requirements changed. Keep the same transcript, course availability, grade assumptions and preferences when comparing. If a path did not exist, explain that and offer a separately labeled general-elective comparison. Do not rank incomplete or ineligible scenarios as recommendations.
8. **Export.** Provide an accessible print/PDF summary for advising, a CSV of term assignments, a versioned local JSON plan for reload and, for known meetings, an optional calendar file. The advising view should fit a short meeting. Lead with target term, proposed courses, critical decisions, unresolved questions and applicable sources. Include an independent-planner notice and data dates. Leave grades out of shareable summaries by default.

On mobile, show one term at a time with a persistent comparison switch. Support loading, empty, partial, stale and infeasible states. If the inputs change during a solve, cancel the superseded request or discard its result. Ask before replacing a saved plan.

## 9. Engineering contract

Use this layout as a starting point for a new repository.

```text
apps/web/
apps/api/
packages/planner/       # rules, audit, GPA, solver, independent validator
data/sources/           # public source inventory and revisions
data/catalogs/          # one directory per edition
data/offerings/         # dated forecasts and public section snapshots
fixtures/               # synthetic student and schedule data
tests/                  # unit, integration, exhaustive and browser tests
docs/                   # decisions, coverage, assumptions, maintenance
```

| API | Contract |
|---|---|
| GET /catalogs | List available editions, branches, coverage, sources and revision dates |
| POST /audit | Return allocation ledger, requirement tree, unmet checks and unresolved evidence |
| POST /plans | Solve and validate a scenario with a bounded run time |
| POST /compare | Compare eligible and hypothetical editions or changed constraints using immutable inputs |
| POST /explain | Return a rule trace or a tested counterfactual with the changed constraints and deltas |
| POST /gpa | Evaluate posted and projected GPA ledgers and repeat assumptions |

Use one shared schema for CLI and API. Generate client types from the API contract. Include a runnable example request and response. A plan response must distinguish solver status, independent validation, source coverage, projected finish, unverified assumptions and outstanding graduation checks. Request-scoped computation is enough for the initial local build. Add a cancellable job queue only if measurements justify it.

**Privacy.** Default to an anonymous local session. Avoid collecting names, student IDs, login credentials and unnecessary document content. Never commit real academic records, include them in URLs or log request bodies. Make local saving opt-in and provide clear export and delete controls. Use synthetic examples for screenshots. Validate import types, sizes and contents. Escape spreadsheet formula prefixes in exported text fields. Keep any hosted deployment separate from the local-first demo and disclose where computation happens.

## 10. Milestones and release gates

Work through these in order. Complete each milestone with running code, tests and a short demonstration. Continue through subsequent milestones without waiting for routine design approvals. Keep a concise status file if the build spans more than one coding session.

| Milestone | Build | Exit test |
|---|---|---|
| 1. Working example | Typed data, CLI, minimal CP-SAT solver, fixture, independent check and a simple term view | All five scenarios in §1 and the no-delay control pass. A course move visibly recomputes the result. |
| 2. Current BSCS | 2026–27 catalog, Core IMPACTS, general electives, three concentrations, transcript editor and rule traces | A complete synthetic audit and a near miss for every branch. Applied credit reconciles to the ledger. |
| 3. History | All ten archived degree and core versions, version mapping, difference reports and eligibility screen | Every edition passes its own positive and negative tests. A gap in evidence is visible. |
| 4. Real scheduling | Section imports, forecast adapter, links, part terms, travel and work constraints | A section conflict can change the selected courses and finish date. Forecasts never appear as booked sections. |
| 5. Decisions | Grade projections, bottleneck re-solves, alternate objectives, graph, comparisons and exports | Every displayed delta is reproducible. Save and reload preserve the plan and evidence. |
| 6. Release | Performance tests, accessibility, full end-to-end demo, documentation and CI | A clean checkout runs locally without private credentials, online access to KSU at runtime or paid APIs. |

If the first release must be staged, mark a preview by the years and features that actually pass. The eleven-edition requirement remains outstanding until all eleven are implemented. Do not count a dropdown or a set of links as working catalog support.

### Minimum regression suite

For **each** edition create one fully allocated passing synthetic transcript, a near miss with enough total credits but a missing required course, and a boundary-grade case. Add one passing case per available pathway. Preserve reviewed expected results separately from imported data. Derive expected outcomes independently from source records and hand-checked examples.

| Case | Expected behavior |
|---|---|
| Old general education, modern student | An Areas A–E audit retains its own subgroups. Modern Core IMPACTS rules never overwrite it. |
| 2019–20 compared with 2020–21 | The additional 12-hour block and changed major/elective structure appear in the diff. |
| 2025–26 compared with 2026–27 | Historical B language, current registration defaults and any documented exception appear as separate evidence. |
| Earned CS 3642 vs required AI 3642 | An unverified prefix match remains pending. A scoped, verified equivalence can resolve it without awarding duplicate credit. |
| Student first enrolled in Fall 2024 | 2019–20 is hypothetical without a supported exception. A later major change and readmission adjust the candidate window. |
| Catalog timeline has one summer-only year | Count enrollment in the correct academic year. A full missed academic year triggers a separate continuity check. |
| Non-greedy allocation | With X eligible for A or B and Y only for A, use Y for A and X for B. |
| Carryovers | 44 qualifying raw general education hours with the required surpluses can produce 42 core plus 2 major hours. Missing surplus cannot be invented. |
| General major electives | 9 eligible CS hours plus 6 approved other hours passes. 6 CS plus 9 other hours fails. |
| Alternate prerequisites | A qualifying CPE 3000 grade and discrete math can satisfy the CS 3305 route without awarding CSE 1322 degree credit. |
| Lab repeat | A first-time programming student needs both components. A valid partial repeat retains the passed component. |
| Same-term ordering | CS 3502 can accompany CS 4504 under the current rule with all other prerequisites satisfied. It cannot accompany a first attempt at CS 4850 as its sole prerequisite evidence. |
| Residency | 120 total with only 20 upper-division KSU major hours fails that check, even if other residence checks pass. |
| Legislative requirement | Out-of-state U.S. history credit can leave Georgia history unresolved. Clearing it by exam adds zero course hours. |
| GPA arithmetic | A three-hour KSU C repeated for A plus a separate three-hour B gives institutional 3.50 and cumulative 3.00, with six unique earned hours. Verify 8 quality points over 3 GPA hours displays 2.66. |
| W followed by a failed attempt | The withdrawal is excluded from GPA but can matter for third-attempt permission. |
| Section time boundaries | The same weekday/time in non-overlapping sessions can work. A 10-minute gap between Marietta and Kennesaw fails a user-set 45-minute buffer. |
| Flexible work | Ten hours in fragments shorter than the required shift minimum do not satisfy the job constraint. |
| Missing offering | A partial file yields unknown availability. A complete snapshot with no valid section can rule out a course in that term. |
| Time limit | No incumbent is inconclusive. A valid incumbent without an optimality proof is labeled accordingly. |
| Tampered result | An invalid credit allocation or overlapping meeting is caught by the independent validator. |

For tiny random curricula, enumerate all legal assignments and compare feasibility and earliest finish with the solver. Include alternative prerequisite branches, credit caps, concurrent groups and at least one impossible instance. Check that relaxing only a constraint cannot worsen a proven optimum when the objective and domain stay fixed. Run browser tests for the sample, keyboard course move, impossible deadline, compare, export, reload and clear-data flows. Measure solve times for the small fixture, a first-year student and an eleven-edition comparison. Report timings with hardware, version, search limit and proof status.

## 11. What to deliver

- A runnable application, CLI, source inventory, reviewed rule files, synthetic fixtures, test suite, and setup instructions. Include one command each to install, run the demo, run tests, validate catalogs and rebuild public data from local snapshots.
- A concise README with the sample question, an image or recording of the course move, the optimization model in plain language and a walkthrough for a student and a technical reviewer.
- A coverage report for every edition, with original sources, import dates, unresolved mappings and the test applied to each major rule. Document how to add the next catalog without editing solver code.
- A short final engineering report stating what actually runs, how to launch it, which tests passed or failed, actual benchmark results, unsupported cases and outstanding sources. Distinguish sample results from KSU data.

Start by inspecting the repository and project instructions. Write a brief implementation sequence, then implement milestone 1 immediately. If a public source is inaccessible, keep building against the clearly labeled fixture, record the specific missing evidence and finish all independent work. Leave a working app at every checkpoint.
