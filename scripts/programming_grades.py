"""Compare programming grade statements with each semester in that publication year."""

import argparse
import json
import re
from pathlib import Path
from subprocess import SubprocessError

from packages.planner.catalog import YEARS, Edition, catalog
from packages.planner.semester import (
    ProgrammingGrades,
    academic_terms,
    programming_reviews,
    term_for,
)
from scripts.course_evidence import HEADER, evidence, pages_of, read_pdf
from scripts.owl_evidence import course_detail, read_detail

EARLY = {"CS 1302": ["CS 1301"], "CS 3304": ["CS 1302"], "CS 3501": ["CS 1302"]}
SEPARATE = {
    **{c: ["CSE 1321", "CSE 1321L"] for c in ["CSE 1322", "CSE 1322L"]},
    **{c: ["CSE 1322", "CSE 1322L"] for c in ["CS 3305", "CS 3410", "CS 3503", "SWE 3313"]},
}


def targets(degree: Edition) -> dict[str, list[str]]:
    return EARLY if "CS 1302" in degree.courses else SEPARATE


def stated(text: str, pair: list[str]) -> str | None:
    """Only read the named route. A B on an alternate course cannot qualify the pair."""
    line = re.split(
        r" (?:Concurrent:|Corequisite:|Description\b|The second\b|The course\b|This course\b|An introduction\b|Introduction\b)",
        " ".join(text.split()),
        maxsplit=1,
    )[0]
    if not line.startswith("Prerequisite: "):
        raise ValueError("Missing prerequisite text")
    expr = line.removeprefix("Prerequisite: ").rstrip(".").replace("'", '"')
    group = " and ".join(pair)
    if group not in expr:
        raise ValueError("Missing the named programming prerequisite")
    if expr == group or expr in {
        "CS 1301 and MATH 1113",
        "CS 1301 or CSE 1301",
        "MATH 2345, and CS 1302",
        f"MATH 2345 and ({group})",
        f"({group})",
        f"({group}) or (IT 1323 and IT 1323L)",
    }:
        return None
    if re.fullmatch(
        rf'A grade of "B" or (?:better|higher) in (?:both )?{group}|{group} with a grade of "B" or better in both',
        expr,
    ):
        return "B"
    match = re.fullmatch(
        rf'\(MATH 2345 or CSE 2300\) and [\[(]\({group}( each with a "B" or (?:better|higher))?\), '
        r'or MTRE (?:2610|2710) with a "B" or (?:better|higher), or CPE 3000 with a "B" or (?:better|higher)[\])]',
        expr,
    )
    if match and expr.count("(") == expr.count(")") and expr.count("[") == expr.count("]"):
        return "B" if match[1] else None
    raise ValueError("Review the wording of the programming grade")


def semester_grade(text: str, pair: list[str]) -> str:
    """Require one unambiguous record of the minimum for each named component."""
    prefix, marker, body = text.partition("Prerequisites:")
    if not prefix or not marker or marker in body:
        raise ValueError("Check the semester prerequisite field")
    grades = set()
    previous = None
    for course in pair:
        label = rf"Undergraduate Semester level {re.escape(course)}\b"
        if len(re.findall(label, body)) != 1:
            raise ValueError("Missing or repeated semester minimum")
        row = re.search(label + r" Minimum Grade of ([BC])(?=\s|\)|$)", body)
        if not row:
            raise ValueError("Unknown semester minimum")
        if previous and body[previous.end() : row.start()].strip() != "and":
            raise ValueError("Review how the lecture and lab grades are grouped")
        grades.add(row[1])
        previous = row
    if len(grades) != 1:
        raise ValueError("Lecture and lab minimums differ")
    return grades.pop()


def course_fragments(path: Path, degree: Edition) -> dict[str, tuple[str, str]]:
    targets_here = targets(degree)
    entries = {}
    paths = (
        [path]
        if path.is_file()
        else [path / f"y{degree.year[2:4]}_{code.replace(' ', '')}.txt" for code in targets_here]
    )
    for piece in paths:
        if piece == path:
            source, text = read_pdf(piece, degree.year)
        else:
            code = next(c for c in targets_here if c.replace(" ", "") == piece.stem[4:])
            raw = piece.read_bytes()
            source = evidence(piece, raw, degree.year, code)
            text = raw.decode()
        body = "\n".join(pages_of(text, source))
        for match in HEADER.finditer(body):
            code = match[1] + " " + match[2]
            if code in targets_here:
                if code in entries or source.edition != degree.year:
                    raise ValueError(f"Duplicate or mismatched course {code}")
                entries[code] = (source.content_hash, body[match.end() : match.end() + 600])
    if entries.keys() != targets_here.keys():
        raise ValueError(f"Missing course evidence in {degree.year}")
    return entries


def replay(path: Path, semester: Path, degree: Edition) -> dict[str, ProgrammingGrades]:
    entries = course_fragments(path, degree)
    floors = {
        r.courses[0]: r.grade for r in degree.rules if r.group == "field" and r.operator == "course"
    }
    results = {}
    for code, pair in targets(degree).items():
        if len({floors[c] for c in pair}) != 1:
            raise ValueError(f"Compare lecture and lab separately in {degree.year}")
        course_hash, fragment = entries[code]
        listings, hashes = {}, {}
        for period in academic_terms(degree.year):
            term = term_for(period)
            raw, _, hashes[term] = read_detail(semester, period, code)
            _, _, detail = course_detail(raw, code, term)
            listings[term] = semester_grade(detail, pair)
        row = ProgrammingGrades(
            applies_to=pair,
            degree_minimum=floors[pair[0]],
            stated_in_course=stated(fragment, pair),
            listings=listings,
            version="0" * 16,
        )
        row.version = row.fingerprint(degree.year, code, course_hash, hashes)
        results[code] = row
    return results


def course_path(folder: Path, year: str) -> Path:
    if year in {"2016-2017", "2025-2026"}:
        return folder
    return folder / ("soar-2026.pdf" if year == "2026-2027" else f"{year}.pdf")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "captures",
        type=Path,
        help="Folder containing saved Owl Express and rendered catalog details",
    )
    parser.add_argument("--year", choices=YEARS)
    parser.add_argument("--candidate", type=Path, help="Write a new candidate for inspection")
    args = parser.parse_args()
    rows = {}
    try:
        for year in [args.year] if args.year else YEARS:
            path = course_path(args.captures, year)
            matched = replay(path, args.captures, catalog(year))
            if not args.candidate and matched != programming_reviews().get(year):
                raise ValueError(f"Review the printed grades or the semester source for {year}")
            rows[year] = {code: m.model_dump() for code, m in matched.items()}
            print(f"{year} · {len(matched)} programming checks")
        if args.candidate:
            with args.candidate.open("x", encoding="utf-8") as output:
                json.dump(rows, output, indent=2)
                output.write("\n")
    except (ValueError, KeyError, StopIteration, SubprocessError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
