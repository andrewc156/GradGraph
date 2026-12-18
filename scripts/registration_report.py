"""Validate enrollment evidence and render its review scope offline."""

import argparse
import json
from collections import Counter

from packages.planner.catalog import CURRENT, DATA, ROOT, YEARS, Source, catalog, policy_sources
from packages.planner.course_pages import load_pages
from packages.planner.directory import load_directory
from packages.planner.enrollment import rulebook, strict_cycles
from packages.planner.records import DEPARTMENT_GPA, REPEATS
from packages.planner.semester import locator, term_for
from scripts.course_directory import archive
from scripts.owl_evidence import REFERENCE_HOURS, cases, missing_cases, reference_cases

OUTPUT = ROOT / "docs" / "registration.md"
REPEAT_LINKS = DATA / "repeat_links.json"


def semester_review(book):
    by_course = {}
    terms = []
    missing = set(missing_cases())
    for code, course in (*cases(), *sorted(missing)):
        key, url = locator(code, course)
        term = term_for(code)
        source = book.semester_source(course, term)
        if not source or source.source_id != key or source.url != url:
            raise ValueError(f"Check the registration evidence for {course} in {term}")
        if (source.review_state == "unavailable") != ((code, course) in missing):
            raise ValueError(f"Check missing registration evidence for {course} in {term}")
        if term not in terms:
            terms.append(term)
        by_course.setdefault(course, {})[term] = f"[{source.review_state}]({url})"
    semester_total = sum(len(v) for v in by_course.values())
    for course, options in load_directory(CURRENT).manifest.topic_hours.items():
        for term, listing in options.items():
            source = book.semester_source(course, term)
            if (
                term not in by_course.get(course, {})
                or not source
                or source.source_id != listing.source_id
                or source.url != listing.url
                or source.review_state != "conflict"
                or not book.courses[course].topic_specific
            ):
                raise ValueError(f"Check the published topic credit for {course} in {term}")
    for code, entry in book.courses.items():
        conflict = entry.semester_routes or entry.semester_corequisite
        if conflict or entry.campus_restriction:
            for term in ("Fall 2026", "Spring 2027", "Summer 2027"):
                source = book.semester_source(code, term)
                if (
                    term not in by_course.get(code, {})
                    or not source
                    or (conflict and source.review_state != "conflict")
                ):
                    raise ValueError(
                        f"Missing reviewed registration difference for {code} in {term}"
                    )
    return [
        "## Registration in a specific semester",
        "",
        (
            "The [semester checks](../tests/test_owl_evidence.py) cover "
            f"{semester_total - len(missing)} public Owl Express entries and {len(missing)} blank responses. "
            "An unavailable detail page proves neither a canceled section nor a replacement. "
            "For CSE 1322 and its lab, the first programming pair needed B in 2025–26 and C in 2026–27. "
            "CS 3305, CS 3410 and CS 3503 show the same change for the second pair. "
            "MTRE 2710 and CPE 3000 still need B for the alternate CS 3305 route. "
            "These pages describe registration. They cannot amend the published progression requirement of a degree."
        ),
        "",
        (
            "SWE 3313 lists C for the programming pair in all six semesters. Owl Express also lists "
            "CSE 1302, IT 1324 or both IT 1323 and IT 1323L. The course catalog lists only the CSE 1322 pair. "
            "Confirm an alternate route with CCSE and enter any prerequisite substitution for SWE 3313. "
            "For CSE 1322 with MATH 1112 or an error after a transfer substitution, see the "
            "[CCSE bypass guidance](https://campus.kennesaw.edu/colleges-departments/ccse/advising/forms/prereq-bypass-form.php)."
        ),
        "",
        (
            "For CPE 2200 the semester listings require EE 2501 on every route. They allow CPE 1000, "
            "CPE 1001L or EE 1000 in place of ENGR 1000. The catalog names ENGR 1000. "
            "Confirm an alternative with Computer Engineering. "
            "The three 2026–27 details for CPE 3000 require Engineering Standing in addition to four courses. "
            "For MTRE 2710 an approved placement may replace the math course. The app cannot establish "
            "placement from a self-reported test score. CSE 4983 requires senior standing. The semester "
            "pages for CS 4400, CS 4493 and CSE 4983 do not establish the required GPA or permissions."
        ),
        "",
        (
            "Owl Express requires the matching lab for ECET 2111 and ECET 2300 in all three "
            "semesters. The lecture entries in the catalog omit that requirement. "
            "The [timing tests](../tests/test_semester_corequisites.py) enforce same-term enrollment "
            "even after an earlier lab pass, unless the department confirms a pairing exception. "
            "A lab taken on its own follows its own catalog entry. An exception to lab timing "
            "does not establish physics credit. Check PHYS 2212K and the additional introductory "
            "routes for EE 2301 and EE 2501 with the department."
        ),
        "",
        (
            f"CS 2290 has three hours in the [catalog]({book.source_for(book.courses['CS 2290']).url}) "
            "and one to three in Owl Express. GradGraph plans three hours by default. For a one- or "
            "two-hour KSU award in a listed term, enter the attempt, topic and credit evidence in Record "
            "and mark the hours confirmed. [The tests](../tests/test_topic_hours.py) keep this decision "
            "separate from permission to enroll. Neither decision carries into a different term."
        ),
        "",
        (
            "For both SWE 3683 and SWE 4633 all three 2026–27 semester listings name CS 3304. "
            "Both catalog entries name CS 3305. The planner keeps CS 3305 and highlights the "
            "difference when that path is used. Check either Data Structures code with the department."
        ),
        "",
        (
            "For IT 4323, all three listings agree with the catalog on IT 3123. The alternative is "
            "CS 3501 in Owl Express and CS 3503 in the catalog. A scoped prerequisite decision "
            "can resolve the difference for registration without changing degree credit."
        ),
        "",
        (
            "For CSE 2300 the catalog requires B in CSE 1321 and its lab plus C in MATH 1113, 1190 or 1179. "
            "Owl Express also shows CSE 1301 and CSE 1311 at C. Its parentheses leave unclear which "
            "options require math. The replay checks the exact grade sequence and grouping and counts "
            "no extra route. Ask CCSE to confirm both requirements before substituting older work."
        ),
        "",
        (
            "In all three 2026–27 semesters, Owl Express adds MATH 1112 at C for MATH 1160, MATH 1190, "
            "PHYS 1111 and PHYS 1112. PHYS 1112 and PHYS 2212 also list PHYS 1211K and PHYS 2211K. "
            "These alternatives still require a decision, and the separate math and physics conditions "
            "both apply. For MATH 3261, both sources list MATH 3260 but disagree about which "
            "programming course counts. Confirm the code and lab requirement. "
            "For SCI 1102, ask whether a D in SCI 1101 or SCI 1101K is sufficient. "
            "The planner keeps the catalog minimum of C in SCI 1101K or a confirmed equivalent."
        ),
        "",
        (
            "For CHEM 1152L the semester record also pairs CHEM 1211L with CHEM 1152. "
            "For CHEM 1212 it also names CHEM 1211K. Neither discrepancy waives the other conditions. "
            "For the combined eCore course CHEM 1211K, the semester page adds CHEM 1210 or MATH 1112 at C "
            "and a separate test option of SAT Math 570 or ACT Math 23. Confirm those routes with KSU. "
            "The chemistry entries for CHEM 1211, its lab and CHEM 1212 group the ALEKS score with "
            "the high school GPA condition. Confirm math placement for the specific chemistry course."
        ),
        "",
        (
            "ECON 2105 and ECON 2106 require MATH 1001 or higher in the catalog. "
            "Owl Express lists MATH 1001, 1111, 1113, 1190, 1501 or STAT 1401 with a C. "
            "Ask about STAT 1401 or another higher math course before relying on that route. "
            "For ENGL 1102 the quarter course ENGL 101 needs an evaluation. "
            "Only enter a semester equivalent after KSU confirms it."
        ),
        "",
        (
            "For introductory language courses ending in 1002, a C in the corresponding 1001 "
            "course is the graded route. A documented placement or approved equivalent may also "
            "allow registration. It awards no extra credit. "
            "Owl Express also names JPN 1001 for JAPN 1002 and FL 1001 for WLC 1002. Confirm any change of prefix separately. "
            "Owl Express still lists JPN 1002 and PERS 2700. Their dated listings cannot establish current eligibility. "
            "ARCH 1000 requires an Architecture major or minor. Confirm any exception with the department."
        ),
        "",
        (
            "MATH 2332 appears in all three semesters. Its listing calls for MATH 1190. "
            "STAT 2332 also permits MATH 1179. The shared number establishes no substitution. "
            "For MATH 2345 all three 2026–27 semesters also allow MATH 1112 at C. "
            "The catalog only lists MATH 1113, 1190 or 1179. Ask Mathematics about MATH 1112 before "
            "using it for Discrete Mathematics. A CCSE programming bypass cannot approve this route."
        ),
        "",
        (
            "For AI 4267, 4732 and 4742 the catalog requires AI 3642. Owl Express also displays CS 3642. "
            "For AI 4277 the semester list adds CS 3642 and CS 4267 as one group. It does not support a mixed pair. "
            "A registration ruling cannot replace a requirement for the AI concentration. "
            "Owl Express lists CS 4242 in 2026–27 with an older Data Structures requirement. "
            "The current archive has no matching course entry. Confirm even if you have a listed grade. "
            "For CS 4492, ask about CS 4242, CS 4267 and CS 4732 or the catalog's AI 4267 and AI 4732 options. "
            "Research still requires department permission. CS 4491 prerequisites depend on the actual topic."
        ),
        "",
        (
            "The [Registrar's duplicate course rule](https://campus.kennesaw.edu/current-students/registrar/registration/registration-errors.php) "
            "applies even when two topics can earn separate credit. For two sections of the same course in "
            "one term, enter each topic on its own record with evidence of different content. "
            "Add **Repeat permission** for each additional planned topic using that one code, topic "
            "and semester in both term fields. A pending decision does not clear registration. "
            "Already registered topics can be marked in progress. "
            "[Topic checks](../tests/test_topic_registration.py) also enforce the grade, permission, "
            "credit amount and meeting schedule of each section. One CRN per course may be locked."
        ),
        "",
        (
            "Under the [Registrar's campus rule](https://campus.kennesaw.edu/current-students/registrar/registration/registration-errors.php), "
            "students registered as Online Learners can take only fully online sections. "
            "Select that official status in **Offerings and solver**. A preferred format alone cannot change it. "
            "All three 2026–27 Owl Express entries exclude Online Learners from CS 3626 even when taught online. "
            "The [campus tests](../tests/test_registration_campus.py) separate this rule from existing awards, "
            "section reserves and forecast formats. Future terms assume the last restriction continues. "
            "Confirm program availability with KSU."
        ),
        "",
        (
            "These public pages do not reliably distinguish timing. The planner uses the catalog for that distinction. "
            "Some pages include an unexplained EXXX Y option. GradGraph grants no credit or permission from it. "
            "[Replay the saved pages](import.md#check-a-semester-in-owl-express) to verify the named grade groups."
        ),
        "",
        "Each link opens the semester record. A dash means no comparison here. A partial check leaves at least one condition for review. A conflict needs the confirmation described above.",
        "",
        "| Course | " + " | ".join(terms) + " |",
        "|---|" + "---|" * len(terms),
        *(
            f"| {course} | " + " | ".join(links.get(term, "—") for term in terms) + " |"
            for course, links in sorted(by_course.items())
        ),
        "",
    ]


def reference_review(book) -> list[str]:
    """Dated course details do not establish eligibility or an equivalence."""
    records = {}
    for stamp, course in reference_cases():
        term = term_for(stamp)
        evidence = book.semester_source(course, term)
        key, url = locator(stamp, course)
        label = "No listing"
        state = "unavailable"
        if course in REFERENCE_HOURS:
            label = f"{REFERENCE_HOURS[course][1]} hours"
            state = "partial"
        if (
            course in book.courses
            or not evidence
            or evidence.source_id != key
            or evidence.url != url
            or evidence.review_state != state
            or not evidence.retrieved_at
            or not evidence.content_hash
        ):
            raise ValueError(f"Review the dated lookup for {course} in {term}")
        records.setdefault(course, []).append(f"[{label}]({url})")
    return [
        "### Additional course references",
        "",
        (
            "Some registration pages refer to a course code with no confirmed enrollment rule here. "
            "These individual lookups check the code, semester and hours where available. "
            "MATH 2008 is a separate elective check. Its listing limits fields of study. "
            "A listed number of hours cannot establish eligibility, equivalence or a scheduled section. "
            "A blank response cannot invalidate prior credit."
        ),
        "",
        "| Course | Fall 2026 | Spring 2027 | Summer 2027 |",
        "|---|---|---|---|",
        *[f"| {code} | " + " | ".join(rows) + " |" for code, rows in sorted(records.items())],
        "",
    ]


def degree_options(book) -> list[str]:
    directory = load_directory(CURRENT).entries
    reviewed = {code for code, entry in book.courses.items() if entry.coverage == "current"}
    missing = {
        leaf.course
        for entry in book.courses.values()
        for leaf in entry.enrollment_rule.leaves()
        if leaf.course and leaf.course not in book.courses
    }
    if missing:
        raise ValueError(f"Missing prerequisite details for {sorted(missing)}")
    lines = [
        "## Registration coverage by degree year",
        "",
        (
            "Each row compares the exact codes in that degree and core with the current course directory. "
            "A current entry supplies registration rules. It does not certify a replacement, an offering or a seat. "
            "Confirm the courses in the last column before relying on them. See the [cross-year checks](../tests/test_legacy_registration.py)."
        ),
        "",
        "| Degree year | Current entries | Only an older entry or no current match |",
        "|---|---:|---|",
    ]
    for year in YEARS:
        if year > CURRENT:
            continue
        named = set(catalog(year).courses)
        if missing := named - book.courses.keys():
            raise ValueError(f"{year} lacks course references for {sorted(missing)}")
        active = named & directory.keys()
        if missing := active - reviewed:
            raise ValueError(f"{year} lacks current enrollment conditions for {sorted(missing)}")
        unavailable = ", ".join(sorted(named - active)) or "None"
        lines.append(f"| {year} | {len(active)} of {len(named)} | {unavailable} |")
    return [*lines, "", "## Course rules", ""]


def repeat_sources() -> dict[str, Source]:
    result = {}
    for year, policies in REPEATS.items():
        references = {s.source_id: s for s in catalog(year).sources}
        if pdf := archive(year):
            references[pdf.source_id] = pdf
        else:
            pages = load_pages(year)
            references.update({row.source.source_id: row.source for row in pages.entries.values()})
        for code, entry in policies.items():
            source = references.get(entry.source_id)
            if not source or source.review_state != "checked" or source.edition != year:
                raise ValueError(f"Review the repeat credit source for {code} in {year}")
            result[source.source_id] = source
    return result


def report() -> str:
    book = rulebook()
    degree = catalog(CURRENT)
    department_gpa = {
        key for key, entry in book.courses.items() if entry.gpa and entry.gpa.basis == "department"
    }
    if department_gpa != DEPARTMENT_GPA:
        raise ValueError("Verify which course permissions can identify a GPA basis")
    if {code for code, row in book.courses.items() if row.repeatable} != set(
        REPEATS.get(CURRENT, {})
    ):
        raise ValueError(
            "Verify the current repeat credit entries and their enrollment rules together"
        )
    credit_pairs = [
        tuple(sorted(pair))
        for s in policy_sources()
        for pair in s.exclusions
        if degree.courses.keys() & set(pair)
    ]
    cautions = [course for s in policy_sources() for course in s.cautions]
    if sorted(credit_pairs) != sorted(tuple(sorted(p)) for p in degree.exclusions) or sorted(
        cautions
    ) != sorted(degree.cautions):
        raise ValueError("Verify current credit exclusions and course guidance against the degree")
    missing = degree.courses.keys() - book.courses.keys()
    if missing:
        raise ValueError(f"Untracked degree options {sorted(missing)}")
    if loops := strict_cycles(book.courses):
        raise ValueError(f"Mandatory prerequisite cycle {loops}")
    counts = Counter(e.coverage for e in book.courses.values())
    indexed = len(load_directory(CURRENT).entries)
    lines = [
        "# Registration evidence",
        "",
        (
            f"Revision `{book.version}` contains {len(book.courses)} course records. "
            f"{counts['current']} have a checked {CURRENT} entry, {counts['prior_edition']} use a provisional older description and {counts['unconfirmed']} have incomplete evidence. "
            "Confirm all provisional requirements, permissions and offerings before relying on a plan. The current snapshot is projected into later terms."
        ),
        "",
        (
            "The [reviewed facts](../data/sources/registration.json) contain the expression trees, section restrictions and original source digests. "
            "A prior course must meet its grade threshold. Under [§2.8](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270), "
            "a concurrent prerequisite can also be met by enrolling together. A corequisite requires enrollment together. "
            "A projected failure can leave a [retake](../tests/test_concurrent_credit.py) without undoing that enrollment. "
            "Documented exceptions are scoped separately for the degree and for registration. "
            "A concentration topic decision for CS 4491 or CSE 4983 must match the exact topic, course "
            "and requirement at audit or completion. Registration permission is checked in the term of enrollment. "
            "For CS 4491, document the prerequisites for that particular offering. "
            "See the [topic tests](../tests/test_topics.py)."
        ),
        "",
        (
            "For [math placement](https://campus.kennesaw.edu/colleges-departments/csm/academics/mathematics/placement/index.php), "
            "the [five courses in §6.10](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=104) "
            "allow either the high school GPA plus a qualifying math test or an approved placement exam. "
            "Check the exact thresholds in the dependency graph. The [ALEKS table](https://campus.kennesaw.edu/colleges-departments/csm/academics/mathematics/placement/interpret-results.php) "
            "names four courses. For MATH 1501, the course entry lists MATH 1113 and §6.10 also allows placement. "
            "For all three terms in 2026–27, Owl Express also shows MATH 1112 at C or an ALEKS score of 76. "
            "Confirm placement with eCore. MATH 1501 and CHEM 1211K list eCore Orientation. "
            "Enter a documented Course permission limited to the course and approved term for an approved MATH 1501 placement. "
            "[Placement tests](../tests/test_placement.py) keep enrollment separate from a posted K award."
        ),
        "",
        (
            "A [minimum-credit prerequisite decision](../tests/test_prerequisite_hours.py) "
            "needs every named source and the specified number of distinct credit hours. "
            "For a documented duplicate, only the retained code supplies hours. "
            "Where course exclusions overlap, the planner uses the largest compatible total "
            "consistent with those decisions. A repeat of the same code cannot add a second award "
            "to one prerequisite substitution."
        ),
        "",
        (
            "In Record, a documented permission with a CRN covers one course and one term. "
            "It cannot waive a prerequisite, open a different section or apply in a later term. "
            "A course-wide permission has no CRN. Course details identify the decision by number without displaying the evidence. "
            "The [approval tests](../tests/test_approval_limits.py) check these limits."
        ),
        "",
        (
            "A major or minor restriction needs specific evidence of eligibility. Enter it as a documented course permission. "
            "The app cannot confirm enrollment in a second program. For CYBR 4490, include the Cybersecurity major "
            "and the requirements of the named topic. It also needs junior standing, starting at 60 earned institutional "
            "hours under [§2.16](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270). "
            "PHIL 4450 uses 60 earned hours including accepted transfer credit. "
            "See the [registration boundaries](../tests/test_topic_registration.py)."
        ),
        "",
        (
            "For [Learning Support](../tests/test_learning_support.py), request the course or enter it in Record. "
            "The planner checks the same-term companion and workload. "
            "[KSU advising](https://campus.kennesaw.edu/current-students/academics/academic-advising/resources/learning-support-advising.php) "
            "and the [MATH 0997 entry](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1258) "
            "specify MATH 1001 despite the general list mentioning MATH 1101. "
            "Check placement, special sections and holds with your advisor. Import CRN links to check a particular pairing."
        ),
        "",
        (
            "The [return checks](../tests/test_registration_gaps.py) distinguish [registration §2.2](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270) from [graduation §5.4](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273). "
            "Spring in one academic year and summer in the next can be three missed terms apart. "
            "A gap in the record prompts review. Only a reported readmission or reinstatement date changes the catalog window on that basis."
        ),
        "",
        (
            "For study elsewhere, record the KSU equivalent and choose Accepted only after confirmation. "
            "A [planned transfer](../tests/test_external_commitments.py) counts toward the chosen workload. "
            "It adds no KSU residence or grade points. Its projected grade can affect repeat exclusions after a return to KSU. "
            "Only earlier completed credit can satisfy a KSU prerequisite. Outside study cannot supply same-term KSU registration. "
            "Confirm authorization, credit posting and the actual timetable with both schools under [§§2.11 and 2.17](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270). "
            "An outside timetable remains unknown even when KSU offers a section with the same code."
        ),
        "",
        (
            "The [prior GPA checks](../tests/test_prior_gpa.py) use quality points and GPA hours from earlier terms. "
            "CS 4400 requires a 3.00 institutional GPA. Ask KSU to confirm the separate cumulative major GPA, directed study limits and permission. "
            "CS 4493 and CSE 4983 do not name a GPA basis. Without a documented choice, the planner conservatively checks both KSU GPAs. "
            "A new elective solely to raise GPA must be requested. Actual registration still depends on departmental clearance."
        ),
        "",
        (
            "To check the current book against the archived PDF, follow the "
            "[offline prerequisite review](import.md#replay-the-current-enrollment-conditions). "
            "The [source tests](../tests/test_registration_evidence.py) compare sufficient routes, "
            "including grouped alternatives, minimum grades and concurrency. "
            "The [course pool tests](../tests/test_course_pool.py) use strict section schedules to check that "
            "software engineering, IT, game design and history choices can fill open slots "
            "without bypassing the major elective list. Other electives outside this reviewed set may be available."
        ),
        "",
        (
            "The [enrollment suite](../tests/test_enrollment.py) checks timing and grades. "
            "[Credit checks](../tests/test_registration_credit.py) compare prerequisites and standing with the hours published for the instruction term. "
            "When that entry is missing, a documented value or scoped substitution can supply evidence. "
            "Using the identical code in the registration book instead is flagged as an assumption. "
            "[Hour prerequisites](../tests/test_earned_hours.py) count earned credit before the term. "
            "An explicit class standing condition uses only KSU instruction under §2.16. "
            "A total earned hours condition, such as HIST 3304, includes accepted external credit. "
            "The [exhaustive credit checks](../tests/test_hour_routes.py) compare all 13,824 placements in 24 cases, "
            "including repeats that change residence without increasing earned credit. "
            "[Random curricula](../tests/test_random_curricula.py) compare the real solver with exhaustive assignments under two sets of credit caps. "
            "[Objective tests](../tests/test_objective_search.py) enumerate schedules with three required and two optional courses under all three profiles. "
            "The [integrated plan suite](../tests/test_degree_plan.py) replays eligibility and actual credit use."
        ),
        "",
        "## Scope of open electives",
        "",
        (
            f"The credit directory has {indexed:,} entries. The search checks enrollment for {counts['current']:,} of them. "
            "An entry needs a credit value, complete course conditions and every named prerequisite alternative in this book. "
            "For example, the [open elective tests](../tests/test_additional_courses.py) check the prior accounting course, "
            "the concurrent data course and a theatre corequisite. Some courses with program restrictions, variable topics, "
            "placements or ambiguous grouping remain outside the search. Confirm restrictions with the department."
        ),
        "",
        (
            "The [engineering rules](https://campus.kennesaw.edu/colleges-departments/spceet/advising/engineering-standing.php) "
            "require separate clearance for Engineering Standing. The base catalog lists the Chemistry I pair, while advising "
            "also lists a Physics II route. Document the college decision. Any permission covers the course and term on that decision. "
            "An earned B in CPE 3000 can meet the CS 3305 route without a new application for standing."
        ),
        "",
        (
            "The [elective bound](optimization.md) can prove the best finish without naming every open option in the first solve. "
            "Every returned plan uses actual course codes and must pass independent replay."
        ),
        "",
        *semester_review(book),
        *reference_review(book),
        *degree_options(book),
        "| Course | Hours | Coverage | Enrollment conditions | Evidence |",
        "|---|---:|---|---|---|",
    ]
    for code, entry in sorted(book.courses.items()):
        src = book.source_for(entry)
        if entry.coverage == "current" and (src.edition != CURRENT or code not in src.locator):
            raise ValueError(f"Check course source for {code}")
        hours = ", ".join(map(str, entry.variable)) if entry.variable else str(entry.credits)
        condition = entry.rule.describe()
        if entry.coverage == "unconfirmed":
            condition = "Current prerequisites unknown. Confirm eligibility and course availability with KSU"
        elif entry.coverage == "prior_edition" and not list(entry.rule.leaves()):
            condition = (
                "No prerequisites listed in the older description. Confirm the current entry"
            )
        if entry.semester_corequisite:
            condition = (
                condition.rstrip(".")
                + f". Owl Express requires {entry.semester_corequisite} in the same term"
            )
        if entry.gpa:
            condition += ". " + entry.gpa.describe()
        if entry.campus_restriction:
            condition += (
                ". Excludes Online Learner status"
                if entry.campus_restriction == "main"
                else ". Requires Online Learner status"
            )
        if entry.note:
            condition += ". " + entry.note
        if entry.semester_routes:
            condition = condition.rstrip(".") + ". " + entry.semester_routes.question
        extra = "".join(
            f" · [{book.sources[key].locator}]({book.sources[key].url})"
            for key in entry.supplemental
        )
        lines.append(
            f"| {code} | {hours} | {entry.coverage.replace('_', ' ')} | {condition} | [{entry.locator}]({src.url}) · {src.retrieved_at[:10]}{extra} |"
        )
    lines.extend(
        [
            "",
            "## Separate credit for distinct topics",
            "",
            (
                "This [reviewed subset](../data/sources/repeatability.json) covers uncapped credit for "
                "different course content and the three-credit option for IS 3397. Record the topic or "
                "field experience and supporting evidence on every credit-bearing attempt. "
                "Repeating the same item retains one credit identity. Separate rules govern permission to "
                "enroll. Confirm capped repeats, additional approvals and unlisted cases with KSU."
            ),
            "",
            (
                "Use the year of the attempt. [Replay the source checks](import.md#verify-distinct-topic-credit) or "
                "inspect the [grade and credit examples](../tests/test_topic_credit.py)."
            ),
            "",
            "| Attempt year | Course and rule location | Hours | Evidence needed |",
            "|---|---|---|---|",
        ]
    )
    references = repeat_sources()
    for year, policies in sorted(REPEATS.items()):
        for code, entry in sorted(policies.items()):
            url = references[entry.source_id].located(entry.locator).url
            amounts = ", ".join(map(str, entry.hours))
            lines.append(f"| {year} | [{entry.locator}]({url}) | {amounts} | {entry.condition} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    links = {key: item.url.partition("#")[0] for key, item in repeat_sources().items()}
    outputs = {OUTPUT: report(), REPEAT_LINKS: json.dumps(links, sort_keys=True, indent=2) + "\n"}
    for path, content in outputs.items():
        if args.check:
            if not path.is_file() or path.read_text() != content:
                parser.error(f"{path.name} is stale. Run make rebuild.")
        else:
            path.write_text(content)


if __name__ == "__main__":
    main()
