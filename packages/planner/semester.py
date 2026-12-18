"""Compare credit options in two same-year publications without changing the audit."""

import hashlib
import json
from datetime import datetime
from functools import lru_cache
from typing import Literal

from pydantic import Field, StrictInt, TypeAdapter

from .catalog import DATA, YEARS, Course, CourseDirectory, Edition, Source, catalog, edition_version
from .records import CourseCode, Model, Term

SEASONS = {"08": "Fall", "01": "Spring", "05": "Summer"}


def term_for(code: str) -> str:
    return f"{SEASONS[code[-2:]]} {code[:4]}"


def term_code(term: str) -> str:
    season, year = term.split()
    return year + next(suffix for suffix, name in SEASONS.items() if name == season)


def locator(code: str, course: str) -> tuple[str, str]:
    subject, number = course.split()
    key = f"owl.{code}.{subject}{number}"
    url = (
        "https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail"
        f"?cat_term_in={code}&crse_numb_in={number}&subj_code_in={subject}"
    )
    return key, url


DIRECTORY = DATA / "sources" / "semester_credits"


class Listing(Source):
    title: str = Field(min_length=1, max_length=200)
    hours: list[StrictInt] = Field(min_length=1, max_length=19)


class SemesterCredits(Model):
    edition: str
    entries: dict[CourseCode, Listing]
    unavailable: dict[CourseCode, Source] = Field(
        default_factory=dict, exclude_if=lambda rows: not rows
    )
    later_terms: dict[CourseCode, list[Listing | Source]] = Field(
        default_factory=dict, exclude_if=lambda rows: not rows
    )


def academic_terms(edition: str) -> tuple[str, str, str]:
    """Order the semester identifiers within one academic year."""
    return edition[:4] + "08", edition[5:] + "01", edition[5:] + "05"


def _semester(degree: Edition, term: str | None) -> str:
    terms = academic_terms(degree.year)
    if term is None:
        return terms[0]
    if term not in terms:
        raise ValueError("Semester outside the selected academic year")
    return term


def listing(
    degree: Edition,
    course: str,
    title: str,
    hours: list[int],
    retrieved: str,
    digest: str,
    *,
    semester: str | None = None,
) -> Listing:
    if (
        course not in degree.courses
        or hours != sorted(set(hours))
        or not hours
        or min(hours) < 0
        or max(hours) > 18
        or not digest
        or not retrieved
        or datetime.fromisoformat(retrieved).tzinfo is None
    ):
        raise ValueError(f"Check the dated credit entry for {course}")
    semester = _semester(degree, semester)
    key, url = locator(semester, course)
    term = term_for(semester)
    expected = degree.courses[course]
    values = sorted({expected.credits, *expected.variable})
    same = hours == values
    return Listing(
        source_id=key + ".hours",
        url=url,
        edition=degree.year,
        locator=f"Owl Express · {course} · {term} credit hours",
        retrieved_at=retrieved,
        content_hash=digest,
        effective_from=term,
        effective_until=term,
        review_state="checked" if same else "conflict",
        format="HTML",
        title=title,
        hours=hours,
        finding="The semester and catalog credit options agree."
        if same
        else (
            f"The catalog allows {', '.join(map(str, values))} hours. "
            f"The semester record lists {', '.join(map(str, hours))}. Confirm the award with KSU."
        ),
    )


def unavailable_listing(
    degree: Edition,
    code: str,
    stamp: str | None,
    digest: str | None,
    *,
    semester: str | None = None,
) -> Source:
    if (
        code not in degree.courses
        or not stamp
        or not digest
        or datetime.fromisoformat(stamp).tzinfo is None
    ):
        raise ValueError(f"Check the missing listing for {code}")
    semester = _semester(degree, semester)
    key, url = locator(semester, code)
    term = term_for(semester)
    return Source(
        source_id=key + ".hours",
        url=url,
        edition=degree.year,
        locator=f"Owl Express · {code} · {term} course detail request",
        retrieved_at=stamp,
        content_hash=digest,
        effective_from=term,
        effective_until=term,
        review_state="unavailable",
        format="HTML",
        finding="No semester entry was displayed. The degree option is unchanged.",
    )


def checked(degree: Edition, review: SemesterCredits) -> tuple[int, int, int]:
    """Rebuild all derived metadata and flag a stale comparison after a catalog change."""
    if degree.year != review.edition:
        raise ValueError("Semester comparison belongs to a different catalog")
    if review.entries.keys() & review.unavailable.keys():
        raise ValueError("A listing cannot also be unavailable")
    for code, source in review.unavailable.items():
        if source != unavailable_listing(degree, code, source.retrieved_at, source.content_hash):
            raise ValueError(f"Check unavailable semester source for {code}")
    matches = 0
    for code, entry in review.entries.items():
        expected = listing(
            degree, code, entry.title, entry.hours, entry.retrieved_at, entry.content_hash
        )
        if entry != expected:
            raise ValueError(f"Review changed semester evidence for {code} in {degree.year}")
        matches += int(entry.review_state == "checked")
    _, spring, summer = academic_terms(degree.year)
    available = {term_for(term): term for term in (spring, summer)}
    for code, rows in review.later_terms.items():
        terms = [available.get(row.effective_from) for row in rows]
        if (code not in review.entries and code not in review.unavailable) or terms not in (
            [spring],
            [summer],
            [spring, summer],
        ):
            raise ValueError(f"Check later terms against the fall record for {code}")
        for semester, row in zip(terms, rows, strict=True):
            if isinstance(row, Listing):
                expected = listing(
                    degree,
                    code,
                    row.title,
                    row.hours,
                    row.retrieved_at,
                    row.content_hash,
                    semester=semester,
                )
            else:
                expected = unavailable_listing(
                    degree, code, row.retrieved_at, row.content_hash, semester=semester
                )
            if row != expected:
                raise ValueError(
                    f"Review changed semester evidence for {code} in {row.effective_from}"
                )
    total = len(review.entries)
    return matches, total - matches, len(degree.courses) - total


class ProgrammingGrades(Model):
    """Grade for a named programming prerequisite, independently of alternate paths."""

    applies_to: list[CourseCode] = Field(min_length=1, max_length=2)
    degree_minimum: Literal["B", "C"]
    stated_in_course: Literal["B", "C"] | None
    listings: dict[Term, Literal["B", "C"]] = Field(min_length=3, max_length=3)
    version: str = Field(pattern=r"^[0-9a-f]{16}$")

    def fingerprint(self, year: str, code: str, course_hash: str, hashes: dict[str, str]) -> str:
        record = self.model_dump(exclude={"version"})
        raw = json.dumps([year, code, course_hash, hashes, record], sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def supported_by(
        self, degree: Edition, code: str, course: Source, semesters: list[Source]
    ) -> bool:
        terms = [term_for(t) for t in academic_terms(degree.year)]
        if [s.effective_from for s in semesters] != terms or set(self.listings) != set(terms):
            return False
        hashes = {s.effective_from: s.content_hash for s in semesters}
        rules = {
            r.courses[0]: r.grade
            for r in degree.rules
            if r.operator == "course" and r.group == "field"
        }
        return (
            len(set(self.applies_to)) == len(self.applies_to)
            and all(rules.get(c) == self.degree_minimum for c in self.applies_to)
            and all(s.review_state != "unavailable" and s.content_hash for s in semesters)
            and self.version == self.fingerprint(degree.year, code, course.content_hash, hashes)
        )


GRADES = DATA / "sources" / "programming.json"


@lru_cache(maxsize=1)
def programming_reviews() -> dict[str, dict[str, ProgrammingGrades]]:
    return TypeAdapter(dict[str, dict[CourseCode, ProgrammingGrades]]).validate_json(
        GRADES.read_bytes()
    )


class CourseCheck(Model):
    course: Course
    captured: str | None
    content_hash: str | None
    semester: Listing | Source | None
    later_terms: list[Listing | Source] = Field(
        default_factory=list, exclude_if=lambda rows: not rows
    )
    programming: ProgrammingGrades | None = Field(default=None, exclude_if=lambda x: x is None)


class CreditComparison(Model):
    year: str
    degree_version: str
    semester_version: str | None
    courses: dict[CourseCode, CourseCheck]


def _primary(degree: Edition) -> dict[str, Source]:
    """Pair each compiled course link with the capture date of its own publication."""
    facts = json.loads((DATA / "sources/editions" / f"{degree.year}.json").read_bytes())
    if edition_version(facts, degree) != degree.version:
        raise ValueError("The degree and its course sources have different revisions")
    if not facts.get("course_details"):
        return {}
    directory = CourseDirectory.model_validate(facts["course_details"])
    sources = {}
    for code, entry in directory.entries.items():
        source = directory.sources.get(entry.source_id)
        course = degree.courses.get(code)
        if source is None or course is None or source.edition != degree.year:
            raise ValueError("Course source missing or from a different edition")
        url = source.located(f"{code} / PDF p. {entry.page}").url if entry.page else source.url
        if url != course.detail_url or source.review_state != "checked":
            raise ValueError("Course link does not match the reviewed source")
        sources[code] = source
    return sources


@lru_cache(maxsize=len(YEARS))
def compare_credits(year: str) -> CreditComparison:
    degree = catalog(year)
    primary = _primary(degree)
    path = DIRECTORY / f"{year}.json"
    revision = None
    sources: dict[str, Source] = {}
    later = {}
    if path.exists():
        raw = path.read_bytes()
        review = SemesterCredits.model_validate_json(raw)
        checked(degree, review)
        revision = hashlib.sha256(raw).hexdigest()[:16]
        sources = review.entries | review.unavailable
        later = review.later_terms
    grades = programming_reviews().get(year, {})
    courses = {}
    for code, course in sorted(degree.courses.items()):
        source = primary.get(code)
        semester = sources.get(code)
        row = grades.get(code) if semester and source else None
        if row and not row.supported_by(degree, code, source, [semester, *later.get(code, [])]):
            row = None
        courses[code] = CourseCheck(
            course=course,
            captured=source.retrieved_at if source else None,
            content_hash=source.content_hash if source else None,
            semester=semester,
            later_terms=later.get(code, []),
            programming=row,
        )
    return CreditComparison(
        year=degree.year, degree_version=degree.version, semester_version=revision, courses=courses
    )
