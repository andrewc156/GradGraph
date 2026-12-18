"""Replay the reviewed 2026–27 registration logic directly from KSU's archived PDF.

Checks the original digest by default. A candidate comparison cannot promote new rules.
"""

import argparse
import re
from pathlib import Path
from subprocess import SubprocessError

from packages.planner.catalog import CURRENT, Source
from packages.planner.enrollment import Predicate, Rulebook, rulebook
from scripts.course_evidence import HEADER, descriptions, pages_of, read_pdf
from scripts.placement_evidence import check_catalog

type Routes = frozenset[frozenset[str]]
ALWAYS: Routes = frozenset({frozenset()})
TIMING = {"Prerequisite": "prior", "Concurrent": "prior_or_same", "Corequisite": "same_term"}


def one(*conditions: str) -> Routes:
    return frozenset({frozenset(conditions)})


def both(a: Routes, b: Routes) -> Routes:
    if len(a) * len(b) > 1_000:
        raise ValueError("Too many route combinations. Review this entry manually.")
    return frozenset(left | right for left in a for right in b)


def modeled(node: Predicate) -> Routes:
    if node.operator == "permission":
        return one("permission")
    if node.operator in {"standing", "earned"}:
        return one(f"{node.operator}.{node.hours}")
    if node.course:
        return one(f"{node.operator}/{node.minimum_grade}/{node.course}")
    if node.operator == "any_of":
        return frozenset(route for child in node.children for route in modeled(child))
    result = ALWAYS
    for child in node.children:
        result = both(result, modeled(child))
    return result


CLEARANCE = {
    "ARCH 1000": "ARCH Majors and Minors Only",
    "LDRS 4490": "Approval of the instructor and department chair",
    "LDT 4490": (
        "Declared Bachelor of Science in Learning, Design, and Technology major or by permission "
        "of the School of Instructional Technology and Innovation director"
    ),
    "TPS 1500": "Theatre and Performance Studies, B.A. major",
    "TPS 2203": "Theatre and Performance Studies, B.A. major",
    "TPS 4490": "Approval of the instructor and departmental chair",
    "HPAL 2020": "Declared HPAL major",
    "HPAL 2250": "Any General Education D2 core curriculum course",
    "CS 2290": "Approval of the instructor, major area committee, and department chair",
    "CS 4400": "Approval of the instructor, major area committee, and department chair",
    "CS 4491": 'A grade of "C" or better in any prerequisite course. Prerequisite course(s) vary depending upon the topic',
    "CS 4493": "Department Permission and GPA of 3.0 or higher",
    "ES 2300": (
        "Exercise Science Major, Exercise Science Interest, Public Health Education Interest, "
        "Public Health Education Major, Biomedical Engineering Minor, or Integrated Health Science Major"
    ),
    "MUTC 2100": "Must be a fully admitted music major or minor; placement determined by proficiency test",
}
MATH_1001_OR_HIGHER = (
    1001,
    1101,
    1111,
    1113,
    1160,
    1179,
    1189,
    1190,
    1501,
    2202,
    2203,
    2306,
    2345,
    3260,
)


def expression(text: str, timing: str, floor: str) -> Routes:
    """Parse OR of AND groups, recursively respecting parentheses and local grade floors."""
    tokens = [part.strip() for part in re.split(r"([()]|\b(?:and|or)\b)", text) if part.strip()]
    if len(tokens) > 200:
        raise ValueError("Too many terms. Review this entry manually.")
    tokens.reverse()

    def take(expected: str) -> bool:
        if tokens and tokens[-1] == expected:
            tokens.pop()
            return True
        return False

    def atom() -> Routes:
        if take("("):
            result = choices()
            if not take(")"):
                raise ValueError("Unclosed prerequisite group")
            return result
        if not tokens:
            raise ValueError("Missing requirement")
        token = tokens.pop()
        if token in {
            "by placement",
            "By Placement",
            "equivalent",
            "its equivalent",
            "the equivalent",
            "Department Permission",
            "instructor permission",
            "Engineering Standing",
        }:
            return one("permission")
        match = re.fullmatch(r"([A-Z]{2,6} [1-4]\d{3}[A-Z]?)(?:\[(B|D|by)\])?", token)
        if not match:
            raise ValueError(f"Unrecognized condition {token!r}")
        if match[2] == "D" and timing != "course":
            raise ValueError("A semester D cannot alter the catalog prerequisite minimum")
        grade = match[2] if match[2] in {"B", "D"} else floor
        when = "prior_or_same" if match[2] == "by" else timing
        return one(f"{when}/{grade}/{match[1]}")

    def required() -> Routes:
        result = atom()
        while take("and"):
            result = both(result, atom())
        return result

    def choices() -> Routes:
        result = required()
        while take("or"):
            result |= required()
        return result

    result = choices()
    if tokens:
        raise ValueError("Unconsumed prerequisite text")
    return result


def clause(code: str, timing: str, body: str) -> Routes:
    line = body.strip().removesuffix(".")
    if timing == "prior":
        if CLEARANCE.get(code) == line:
            return one("permission")
        if code.startswith("HIST ") and (
            hours := re.fullmatch(r"Must have earned (?:at least )?(30|45) credit hours", line)
        ):
            return one(f"earned.{hours[1]}")
        if code == "PHIL 4450" and line == "At least 60 earned credit hours":
            return one("earned.60")
        if code == "CYBR 4490" and line == (
            "Junior/Senior Standing, and Cybersecurity Major. Additional requirements may vary by topic"
        ):
            return one("standing.60", "permission")
        theatre = {"TPS 3403": "TPS 1500", "TPS 4323": "TPS 3403"}
        if code in theatre and line == "TPS Major. " + theatre[code]:
            return one("permission", "prior/C/" + theatre[code])
        if code == "IT 4493" and line == "60 Credit Hour Completion (junior standing)":
            return one("standing.60")
        if code == "CSE 4983" and line == "Senior standing":
            return one("standing.90", "permission")
        if code == "IS 3397" and line == (
            "IS 3100 and approval of the Career and Internship Advisor (KSU Career Planning and Development)"
        ):
            return one("prior/C/IS 3100", "permission")
        if code == "IS 3100" and line == (
            '(Earned grade of "B" or higher in ACCT 2101, ACCT 2102, ECON 2105, ECON 2106 and IS 2200) '
            "or (Admission to a Coles BBA program or a Coles Partner Student)"
        ):
            return one("permission") | one(
                "prior/B/ACCT 2101",
                "prior/B/ACCT 2102",
                "prior/B/ECON 2105",
                "prior/B/ECON 2106",
                "prior/B/IS 2200",
            )
        if code == "IS 2200" and line == "ENGL 1101 and (MATH 1001 or higher)":
            return frozenset(
                frozenset({"prior/C/ENGL 1101", f"prior/C/MATH {n}"}) for n in MATH_1001_OR_HIGHER
            )
        if code in {"ECON 2105", "ECON 2106"} and line == "MATH 1001 or higher":
            return frozenset(frozenset({f"prior/C/MATH {n}"}) for n in MATH_1001_OR_HIGHER)

    if code == "IT 3203":
        line = line.replace(" with 'C' or better", "").replace(" OR ", " or ")
    if code == "IT 3883":
        line = line.replace(", minimum grade of 'C'", "")
    if code == "IT 4523" and timing == "prior" and line == "IT 3503 or concurrent":
        return one("prior_or_same/C/IT 3503")

    floor = "C"
    if m := re.match(r'^A grade of "([BC])" or better in (?:both )?', line):
        floor = m[1]
        line = line[m.end() :]
    # The published CSE 2300 clause has an unmatched opening parenthesis and
    # one grade qualifier after the lecture/lab pair. Check both components.
    if code == "CSE 2300":
        line = line.replace(
            '((CSE 1321 and CSE 1321L with a grade of "B" or higher)',
            "(CSE 1321[B] and CSE 1321L[B])",
        )
    line = line.replace(' with a "B" or higher', "[B]")
    line = line.replace(" (may take concurrently)", "[by]")
    line = line.replace("by placement to MATH 1113 or higher", "by placement")
    line = re.sub(r" *, +(?=and |or )", " ", line)
    if code == "MATH 1160":
        line = line.replace(", ", " or ")
    if code == "CPE 3000":
        line = line.replace(", ", " and ")
    return expression(line, timing, floor)


def printed(code: str, text: str) -> Routes:
    if not text.strip():
        return ALWAYS
    prefix, *parts = re.split(r"\b(Prerequisite|Concurrent|Corequisite):", text)
    if prefix.strip() or not parts:
        raise ValueError("Expected a registration clause heading")
    result = ALWAYS
    for heading, body in zip(parts[::2], parts[1::2], strict=True):
        result = both(result, clause(code, TIMING[heading], body))
    return result


def compare(text: str, source: Source, book: Rulebook) -> tuple[int, int]:
    """Fail on an omitted entry, stale PDF locator or any change in sufficient conditions."""
    entries = {code: row for code, row in book.courses.items() if row.coverage == "current"}
    if not entries:
        raise ValueError("Missing current course entries")
    directory = descriptions(text, set(entries), source)
    if missing := entries.keys() - directory.keys():
        raise ValueError(f"Missing course entries {sorted(missing)}")
    pages = pages_of(text, source)
    if any(entry.placement for entry in entries.values()) or "MATH 1501" in entries:
        check_catalog(pages, book)
    raw = "\n".join(pages)
    route_count = 0
    for match in HEADER.finditer(raw):
        code = match[1] + " " + match[2]
        if code not in entries:
            continue
        rule = entries[code]
        printed_entry = directory[code]
        if printed_entry.title != rule.title or printed_entry.hours != sorted(
            {rule.credits, *rule.variable}
        ):
            raise ValueError(f"{code} title or hours differ")
        if (
            rule.source_id == "catalog26"
            and rule.locator != f"{code} / PDF p. {printed_entry.page}"
        ):
            raise ValueError(f"{code} PDF page differs")
        fragment = raw[match.end() : match.end() + 1300]
        before, marker, _ = fragment.partition("Description")
        if not marker or HEADER.search(before):
            raise ValueError(f"{code} missing description boundary")
        try:
            routes = printed(code, " ".join(before.split()))
        except ValueError as exc:
            raise ValueError(f"{code} needs manual review. {exc}") from exc
        if code == "CS 4493" and (
            rule.gpa is None or rule.gpa.hundredths != 300 or rule.gpa.basis != "department"
        ):
            raise ValueError("CS 4493 GPA differs from the course entry")
        # §6.10 explicitly includes eCore Calculus I. Its course description
        # names only Precalculus. Keep the two independent sources testable.
        if code == "MATH 1501":
            if routes != one("prior/C/MATH 1113"):
                raise ValueError("Review the course-level requirement for MATH 1501")
            routes |= one("permission")
        if routes != modeled(rule.rule):
            raise ValueError(f"{code} prerequisite routes differ")
        route_count += len(routes)
    return len(entries), route_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument(
        "--candidate",
        action="store_true",
        help="Compare a fresh capture without approving or changing the original",
    )
    args = parser.parse_args()
    try:
        book = rulebook()
        expected = None if args.candidate else book.sources["catalog26"]
        source, text = read_pdf(args.path, CURRENT, expected)
        if args.candidate:
            print(f"Unreviewed candidate · SHA-256 {source.content_hash}")
        count, routes = compare(text, source, book)
        print(
            f"{CURRENT} · {count} current entries · {routes} sufficient routes · "
            f"{len(book.courses) - count} non-current entries outside this check"
        )
    except (KeyError, OSError, ValueError, SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
