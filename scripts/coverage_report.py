"""Rebuild the evidence and change report from the immutable public snapshots."""

import argparse
import hashlib
from collections import Counter
from itertools import pairwise

from packages.planner.catalog import ROOT, YEARS, catalog, policy_sources
from packages.planner.course_pages import course_pages
from packages.planner.directory import DIRECTED, course_directory
from packages.planner.history import difference
from packages.planner.library import library
from packages.planner.semester import DIRECTORY as SEMESTERS
from packages.planner.semester import SemesterCredits, checked, compare_credits, programming_reviews
from scripts.programming_grades import targets

DEST = ROOT / "docs" / "catalogs.md"


def semester_checks(items) -> list[str]:
    lines = [
        "## Credit hours by semester",
        "",
        (
            "These [checks](../tests/test_semester_credits.py) compare each degree and core course "
            "with Owl Express for fall, spring and summer of that academic year. An exact match "
            "requires every allowed credit value, including ranges. Semester titles can be abbreviated. "
            "A blank response confirms neither credit nor availability. The degree and course "
            "publications remain the primary evidence. A missing semester listing cannot remove an elective."
        ),
        "",
        (
            "Each linked record includes the original URLs, dates and SHA-256 hashes. "
            "Each term column counts matches against courses in that edition. The next three columns count individual course and term pairs. "
            "The table shows the first 16 hash digits for the comparison file. "
            "[Replay instructions](import.md#compare-semester-credit-options-across-years) cover new or changed pages."
        ),
        "",
        "| Edition | Fall | Spring | Summer | Different hours | No listing | Unchecked | Retrieved | Revision |",
        "|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    notes = []
    for item in items:
        path = SEMESTERS / f"{item.year}.json"
        if not item.available or not path.exists():
            lines.append(f"| [{item.year}]({item.url}) | — | — | — | — | — | All | — | — |")
            continue
        raw = path.read_bytes()
        review = SemesterCredits.model_validate_json(raw)
        degree = catalog(item.year)
        checked(degree, review)
        later = [(code, row) for code, rows in review.later_terms.items() for row in rows]
        rows = [*(review.entries | review.unavailable).items(), *later]
        dates = sorted({s.retrieved_at[:10] for _, s in rows})
        if not dates:
            raise ValueError(f"Missing semester controls for {item.year}")
        by_term = Counter(
            s.effective_from.split()[0] for _, s in rows if s.review_state == "checked"
        )
        states = Counter(s.review_state for _, s in rows)
        size = len(degree.courses)
        counts = " | ".join(f"{by_term[term]}/{size}" for term in ("Fall", "Spring", "Summer"))
        link = "../" + str(path.relative_to(ROOT))
        revision = hashlib.sha256(raw).hexdigest()[:16]
        lines.append(
            f"| [{item.year}]({link}) | {counts} | {states['conflict']} | {states['unavailable']} | "
            f"{3 * size - len(rows)} | {', '.join(dates)} | `{revision}` |"
        )
        for code, source in sorted(rows, key=lambda pair: pair[0]):
            if source.review_state != "checked":
                notes.append(
                    f"- [{code}, {source.effective_from}]({source.url}) · {source.finding}"
                )
    return [*lines, "", *notes, ""] if notes else [*lines, ""]


def programming_checks(items) -> list[str]:
    lines = [
        "## Programming grades in each edition",
        "",
        (
            "The degree column is the BSCS minimum for the work in the second column. "
            "The course column reports only an explicit grade on that route to the next course. "
            "An entry can leave the grade unstated. Other eligibility rules can still apply. "
            "The last three columns give the grade in each semester’s Owl Express listing. "
            "Each value links to the corresponding publication."
        ),
        "",
        (
            "For CS 3410 the 2018–19 course entry and fall listing require B in both components. "
            "The semester listings show C from Spring 2019 through Fall 2020, then B from Spring 2021. "
            "The course entry and BSCS minimum remained B during those semesters. Confirm any exception with CCSE. "
            "The 2026–27 Data Structures entry still names a B for the MTRE or CPE route. "
            "This table concerns only the programming route."
        ),
        "",
        (
            "These [historical controls](../data/sources/programming.json) help explain differences. "
            "A registration listing cannot change a degree rule. For planning a future term use the "
            "[current enrollment checks](registration.md). [Replay the comparisons](import.md#check-programming-grades)."
        ),
        "",
        "| Edition | Earlier work | Degree | Next course | Course | Fall | Spring | Summer |",
        "|---|---|---|---|---|---|---|---|",
    ]
    reviews = programming_reviews()
    for item in items:
        if not item.available or item.year not in reviews:
            lines.append(f"| {item.year} | No grade comparison | | | | | | |")
            continue
        degree = catalog(item.year)
        checked_entries = compare_credits(item.year).courses
        required = targets(degree)
        if reviews[item.year].keys() != required.keys():
            raise ValueError(f"Check the programming coverage for {item.year}")
        for code, pair in required.items():
            evidence = checked_entries[code]
            record = evidence.programming
            if not record or record.applies_to != pair:
                raise ValueError(f"Check both grade publications for {code} in {item.year}")
            label = record.stated_in_course or "Not specified"
            semester_grades = " | ".join(
                f"[{record.listings[s.effective_from]}]({s.url})"
                for s in [evidence.semester, *evidence.later_terms]
            )
            lines.append(
                f"| {item.year} | {' and '.join(pair)} | {record.degree_minimum} | {code} | "
                f"[{label}]({evidence.course.detail_url}) | {semester_grades} |"
            )
    return [*lines, ""]


def report() -> str:
    items = library()
    keys = [
        "core",
        "field",
        "major",
        "electives",
        "grades",
        "course_details",
        "prerequisites",
        "equivalents",
        "graduation",
        "offerings",
    ]
    lines = [
        "# BSCS catalog coverage",
        "",
        (
            "Each edition has five [separately checked publications](../tests/test_publication_evidence.py) "
            "covering the online BSCS, general education, policy index, grading scale and graduation requirements. "
            "The undergraduate PDFs provide a second publication for 2017–18 through 2024–25 and 2026–27. "
            "The notes below explain how the audit handles differences between publications. "
            "Each revision has a content digest and source ledger in its [source file](../data/sources/editions). "
            "A catalog on record stays visible even if attendance appears inconsistent."
        ),
        "",
        (
            "Checked means the published block was transcribed and tested with the cases below. Partial means a decision can still require confirmation. "
            "Current projection means the university's 2026–27 graduation rules apply for planning. "
            "Review [the policy ledger](../data/sources/policy.json) for dates and scopes. "
            "The [original index](../GradGraph_KSU_Catalogs.json) supplies discovery links and cross-checks."
        ),
        "",
        "| Edition | Paths | " + " | ".join(k.replace("_", " ").title() for k in keys) + " |",
        "|---|---:|" + "---|" * len(keys),
    ]
    for item in items:
        lines.append(
            f"| [{item.year}]({item.url}) | {len(item.pathways)} | "
            + " | ".join(item.coverage.get(k, "missing") for k in keys)
            + " |"
        )
    lines.extend(
        [
            "",
            "## Tests and interpretation",
            "",
            (
                f"The [{sum(len(item.pathways) for item in items)} passing ledgers](../fixtures/transcripts.py) are specified independently of the catalog compiler. "
                "They demonstrate allocation, without claiming the historical sections ran. "
                "[Edition tests](../tests/test_editions.py) require 120 hours with no unused credit in every pathway. "
                "Each year also faces an unrelated replacement for CS 4850 and a grade immediately below its published threshold."
            ),
            "",
            "| Check | Example | Evidence |",
            "|---|---|---|",
            "| Rendered publications | Match the selected edition, named courses within each degree block and separate core groups. Confirm program restrictions against the original wording. | [Publication checks](../tests/test_publication_evidence.py), [replay](import.md#compare-a-rendered-catalog-page) |",
            "| Prerequisites versus admission | The 2018–19 admission threshold covers the second pair. The 2025–26 progression condition covers all four. | [Edition boundaries](../tests/test_editions.py) |",
            "| Math, science, field and carryovers | Reject missing labs, missing surplus and invented credit. | [Carryovers](../tests/test_carryovers.py), [lab choices](../tests/test_science_options.py), [substitutions](../tests/test_credit_witnesses.py), [tampering](../tests/test_audit_extra.py) |",
            "| Program recommendations | Allow the full core list and show when a choice departs from the 2025–26 or 2026–27 BSCS guidance. Check that a soft preference cannot override a pin or demand a repeat. | [Audit and schedule](../tests/test_program_guidance.py), [browser](../apps/web/e2e/files.spec.ts) |",
            "| Major, additional and electives | No credit reuse. Check the CS quota, the upper math choice, retired labs and all three concentrations. | [Year-specific ledgers](../tests/test_editions.py) |",
            "| Equivalence | A shared number calls for review. Substitutions and duplicate credit have different effects. | [Approval cases](../tests/test_audit.py), [duplicate credit](../tests/test_duplicate_credit.py), [overlapping restrictions](../tests/test_dual_credit.py) |",
            "| Grade thresholds | Every requirement cites the program, graduation rules or passing scale for its own year. | [Grade evidence](../tests/test_editions.py), [browser checks](../apps/web/e2e/audit.spec.ts) |",
            "| Course details | Check source digests and PDF pages or dated course links. Require exact allowed credits. | [Checks](../tests/test_course_evidence.py), [verification instructions](import.md) |",
            "| Credit restrictions | Zero academic hours never raise GPA or count toward graduation. Courses restricted to business electives or closed to STEM majors keep earned credit and require a BSCS exception for allocation. | [Zero hours](../tests/test_zero_hours.py), [business credit](../tests/test_business.py), [STEM exclusions](../tests/test_stem.py) |",
            "| Directed study | Up to three hours each term, ten toward the degree and three as free electives, including across waivers. | [Credit limits](../tests/test_directed_study.py) |",
            "| Catalog status | A qualifying summer counts. A missed academic year, major change or readmission limits the window. | [Eligibility](../tests/test_history.py), [comparison](../tests/test_compare.py) |",
            "| Missing evidence | Retain the original link. Keep other degrees, the active credit exclusions and registration guidance available. | [API](../tests/test_catalog_availability.py), [browser](../apps/web/e2e/history.spec.ts) |",
            "| Graduation | Verify residence, level, institutional and cumulative GPAs, and the four legislative requirements. | [Checks](../tests/test_graduation.py), [GPA](../tests/test_gpa.py) |",
            "",
            (
                "The 2025–26 and 2026–27 degree entries recommend particular math and lab science choices. "
                "The core entries list other eligible courses. The audit shows which applied choices differ from the degree guidance. "
                "In Plan, open Class preferences to favor the BSCS choices. Each affected core requirement that uses new work adds "
                "one preference point. Previously recorded courses alone add no points. The degree requirements never change."
            ),
            "",
            (
                "A carryover needs an actual fourth math hour or an eighth science hour. "
                "The 2025–26 and 2026–27 cores list individual labs as additional coursework. "
                "The planner allows three distinct listed one-hour labs after a four-hour lab choice. "
                "Confirm that interpretation with advising. These seven hours produce no surplus. "
                "For science the model assigns the surplus to a stand-alone lab or a combined laboratory course. "
                "An ordered sequence uses the second lab. The receiving field or major requires C on that credit. "
                "The catalog does not settle every mixed-grade combination. Confirm the allocation before repeating any course."
            ),
            "",
            (
                "An accepted non-letter grade needs evidence that the receiving minimum is met. "
                "Use the [documented minimum](../tests/test_nonletter_minimum.py) for degree and enrollment thresholds. "
                "In a record, `approved` accepts C, B or A. A legacy `true` covers C. A course substitution alone does not certify a grade. None of these entries adds GPA points."
            ),
            "",
            (
                "The editor limits new degree decisions to the catalog on record by default. Only choose all catalogs with evidence for that scope. "
                "In JSON, set `catalog_year` on a substitution, waiver, topic classification or progression decision. An omitted year has no edition restriction. "
                "The [scope tests](../tests/test_grade_scope.py) check the audit, comparison and GPA projection. A progression exception can lower a published B to C within its scope. It cannot grant registration clearance."
            ),
            "",
            *semester_checks(items),
            *programming_checks(items),
            "## Courses outside the degree lists",
            "",
            (
                "The [per-edition credit indexes](../data/sources/course_hours) include course codes, titles, allowed hours and individual course links or one-based PDF pages. "
                "Coverage is partial. A manifest flags unresolved headings and explicit BBA and STEM restrictions for the year of instruction. "
                "It preserves distinct options such as 3, 6 or 9 and excludes unclear statements. "
                "Zero-credit entries cannot fill a requirement. A matching entry gives no registration permission, course equivalence or repeat authorization. "
                "See [the extraction checks](../tests/test_course_directory.py) and [offline replay instructions](import.md)."
            ),
            "",
            (
                "KSU’s [eCore guidance](https://www.kennesaw.edu/ecore/courses.php) points to the "
                "[USG equivalency table](https://ecore.usg.edu/courses/course-equivalency/). "
                "For July 1, 2026 through June 30, 2027, [41 entries](../data/sources/ecore.json) "
                "include 40 courses in the KSU catalog and PERS 2004, which maps to ELEC 2T00. "
                "The [checks](../tests/test_ecore.py) preserve the four elective-only footnotes, "
                "the STEM exclusions and the distinction between a broad area and a BSCS subgroup. "
                "Check dates, the posted code, lab credit and registration separately."
            ),
            "",
            "## Dated university policies",
            "",
        ]
    )
    for source in policy_sources():
        lines.append(
            f"- [{source.locator}]({source.url}) · {source.retrieved_at[:10]}. {source.finding}"
        )
    for item in items:
        lines.extend(["", f"## {item.year}", ""])
        if not item.available:
            lines.append(f"[Source]({item.url}). Reviewed rules unavailable.")
            continue
        e = catalog(item.year)
        lines.append(
            f"Revision [{e.version}](../data/sources/editions/{e.year}.json). "
            + f"Options include {', '.join(item.pathways.values())}."
        )
        lines.append("")
        details = [course for course in e.courses.values() if course.detail_url]
        unresolved = sorted(c.code for c in e.courses.values() if not c.detail_url)
        lines.append(
            f"Course descriptions checked for {len(details)} of {len(e.courses)} named courses. "
            f"[Dated entries and page numbers](../data/sources/editions/{e.year}.json) appear under `course_details`. "
            "The description supplies the display title when a list uses different wording."
        )
        supplement = course_directory(e.year)
        lines.append("")
        if supplement:
            m = supplement.manifest
            limit = (
                f"{len(m.business_only)} [BBA elective restrictions]({m.source.url}#page={min(m.business_only.values())})"
                if m.business_only
                else "no BBA elective restrictions"
            )
            if m.non_stem:
                limit += (
                    f". {len(m.non_stem)} entries [exclude STEM majors]"
                    f"({m.source.url}#page={min(m.non_stem.values())})"
                )
            missing = sorted(e.courses.keys() - supplement.entries.keys())
            scope = (
                "The degree has separate online entries for " + ", ".join(missing) + "."
                if missing
                else "All named degree courses appear in that index."
            )
            lines.append(
                f"The [wider credit index](../data/sources/course_hours/{e.year}.csv) covers {m.count:,} "
                f"undergraduate entries. {scope} The manifest marks {len(m.directed_study)} directed study entries "
                f"and {limit}. "
                f"[Archive and checksums](../data/sources/course_hours/{e.year}.json), "
                f"[PDF pp. {m.first}–{m.last}]({m.source.url}#page={m.first}). "
                "Headings without a clear credit entry include " + ", ".join(m.unresolved) + "."
            )
        elif extra := course_pages(e.year):
            rows = extra.entries.values()
            lines.append(
                f"The [additional course pages](../data/sources/course_hours/{e.year}.pages.json) "
                f"cover {len(rows)} entries outside the degree lists. "
                f"These include {sum(bool(DIRECTED.search(row.title)) for row in rows)} directed studies, "
                f"{sum(row.business_only for row in rows)} BBA restrictions, "
                f"{sum(row.non_stem for row in rows)} STEM exclusions, "
                f"{sum(0 in row.hours for row in rows)} zero-hour options and "
                f"{sum(bool(row.repeat_condition) for row in rows)} conditional repeat rules. "
                "Confirm unlisted credit with KSU."
            )
        else:
            lines.append("No wider credit index for this year. Confirm unlisted credit with KSU.")
        if unresolved:
            lines.append("")
            lines.append(
                "Unconfirmed course details include "
                + (
                    ", ".join(unresolved)
                    if len(unresolved) <= 20
                    else f"{len(unresolved)} codes. See the edition file for all course labels"
                )
                + "."
            )
        lines.append("")
        for s in e.sources:
            lines.append(
                f"- [{s.locator}]({s.url}) · {s.retrieved_at[:10] if s.retrieved_at else 'no capture'} · {s.review_state}. {s.finding}"
            )
        lines.append("")
        lines.extend(
            "- " + note
            for note in dict.fromkeys(e.notes + e.recommendations)
            if note not in (s.finding for s in e.sources)
        )
    lines.extend(
        [
            "",
            "## Adjacent changes",
            "",
            "For lists, the two sides are removed and added choices. See Compare in the app for every individual sequence and course title. Every inferred prefix lead needs verification.",
            "",
        ]
    )
    for year, next_year in pairwise(YEARS):
        lines.extend([f"### {year} → {next_year}", ""])
        if any(not i.available for i in items if i.year in {year, next_year}):
            lines.extend(
                ["One edition lacks a reviewed rule file. Compare the original catalog pages.", ""]
            )
            continue
        before_codes = catalog(year).courses.keys()
        after_codes = catalog(next_year).courses.keys()
        if before_codes != after_codes:
            if before_codes - after_codes:
                lines.append(
                    "- Removed from the lists · " + ", ".join(sorted(before_codes - after_codes))
                )
            if after_codes - before_codes:
                lines.append(
                    "- Added to the lists · " + ", ".join(sorted(after_codes - before_codes))
                )
        for c in difference(catalog(year), catalog(next_year)).changes:
            if c.kind == "sequence":
                before, after = (
                    str(len(v.split(", "))) + " combinations" if v else "0 combinations"
                    for v in [c.before, c.after]
                )
            elif c.kind == "course" and (c.before is None or c.after is None):
                continue
            else:
                before, after = c.before or "—", c.after or "—"
            subject = " · ".join(x for x in [c.subject, c.branch, c.kind] if x)
            lines.append(f"- **{subject}**. {before} → {after}")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = report()
    if args.check:
        if not DEST.is_file() or DEST.read_text() != output:
            raise SystemExit("Catalog report is stale. Run the rebuild command after review.")
    else:
        DEST.write_text(output)
