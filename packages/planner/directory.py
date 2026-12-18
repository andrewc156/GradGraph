"""Published hours for courses beyond the BSCS lists. These facts never grant enrollment."""

import csv
import hashlib
import io
import re
from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import Field, StrictInt, model_validator

from .catalog import CURRENT, DATA, YEARS, Course, Edition, Source, UnavailableCatalog, catalog
from .course_pages import PageDirectory, PageEntry, course_pages
from .records import Attempt, CourseCode, Identifier, Model, Term, academic_year, normalize_course
from .semester import locator, term_code

DIRECTORY = DATA / "sources/course_hours"
DIRECTED = re.compile(r"\bdirected stud(?:y|ies)\b", re.IGNORECASE)


class CourseHeading(Model):
    title: str = Field(min_length=1, max_length=146)
    page: int = Field(ge=1)


class CreditEntry(CourseHeading):
    hours: list[int] = Field(min_length=1, max_length=19)

    @model_validator(mode="after")
    def values(self) -> Self:
        if self.hours != sorted(set(self.hours)) or min(self.hours) < 0 or max(self.hours) > 18:
            raise ValueError("Check the published course hours")
        return self


class TopicHours(Model):
    """Additional section sizes in one dated registration listing."""

    source_id: Identifier
    url: str
    hours: list[StrictInt] = Field(min_length=1, max_length=18)


class CreditManifest(Model):
    source: Source
    first: int = Field(ge=1)
    last: int = Field(ge=1)
    content_hash: str = Field(pattern="^[0-9a-f]{64}$")
    count: int = Field(ge=1)
    unresolved: dict[CourseCode, CourseHeading | None]
    directed_study: list[CourseCode]
    business_only: dict[CourseCode, int]
    non_stem: dict[CourseCode, int]
    topic_hours: dict[CourseCode, dict[Term, TopicHours]] = Field(
        default_factory=dict, exclude_if=lambda data: not data
    )


def directed_studies(
    entries: dict[str, CreditEntry], unresolved: dict[str, CourseHeading | None]
) -> list[str]:
    return sorted(
        code
        for code, item in (entries | unresolved).items()
        if item and DIRECTED.search(item.title)
    )


class CreditDirectory(Model):
    manifest: CreditManifest
    entries: dict[CourseCode, CreditEntry]

    @model_validator(mode="after")
    def coherent(self) -> Self:
        m = self.manifest
        if (
            m.source.format != "PDF"
            or m.source.review_state != "partial"
            or m.count != len(self.entries)
            or any(not m.first <= entry.page <= m.last for entry in self.entries.values())
            or set(m.unresolved) & self.entries.keys()
            or any(item and not m.first <= item.page <= m.last for item in m.unresolved.values())
            or m.directed_study != directed_studies(self.entries, m.unresolved)
            or any(
                code not in self.entries or not self.entries[code].page <= page <= m.last
                for scope in (m.business_only, m.non_stem)
                for code, page in scope.items()
            )
        ):
            raise ValueError("Inconsistent course directory")
        for code, terms in m.topic_hours.items():
            if code not in self.entries or not terms:
                raise ValueError("A semester comparison requires a catalog entry")
            for term, listing in terms.items():
                year = academic_year(term)
                if (
                    m.source.edition != f"{year}-{year + 1}"
                    or (listing.source_id, listing.url) != locator(term_code(term), code)
                    or listing.hours != sorted(set(listing.hours))
                    or min(listing.hours) < 1
                    or max(listing.hours) > max(self.entries[code].hours)
                    or not set(self.entries[code].hours) < set(listing.hours)
                ):
                    raise ValueError("Check the same-term topic credit evidence")
        return self


def load_directory(year: str, folder: Path = DIRECTORY) -> CreditDirectory:
    if year not in YEARS:
        raise ValueError("Unknown course edition")
    manifest = CreditManifest.model_validate_json((folder / f"{year}.json").read_bytes())
    raw = (folder / f"{year}.csv").read_bytes()
    if manifest.source.edition != year or hashlib.sha256(raw).hexdigest() != manifest.content_hash:
        raise ValueError("Stale or mismatched course directory")
    reader = csv.reader(io.StringIO(raw.decode()), strict=True)
    if next(reader, None) != ["course", "title", "hours", "page"]:
        raise ValueError("Check course directory columns")
    entries = {}
    for code, title, hours, page in reader:
        if normalize_course(code) != code or code in entries:
            raise ValueError("Invalid or duplicate course")
        entries[code] = CreditEntry(
            title=title, hours=[int(h) for h in hours.split("|")], page=int(page)
        )
    return CreditDirectory(manifest=manifest, entries=entries)


@lru_cache(maxsize=len(YEARS))
def course_directory(year: str) -> CreditDirectory | None:
    """Do not replace a missing edition with the nearest available one."""
    if year not in YEARS:
        return None
    try:
        return load_directory(year)
    except (OSError, ValueError, csv.Error):
        return None


def credit_directory(year: str) -> CreditDirectory | PageDirectory | None:
    return course_directory(year) or course_pages(year)


def instruction_year(term: str) -> str:
    start = academic_year(term)
    year = f"{start}-{start + 1}"
    return CURRENT if year > CURRENT and year not in YEARS else year


def topic_listing(course: str, term: str) -> TopicHours | None:
    directory = course_directory(instruction_year(term))
    return directory.manifest.topic_hours.get(course, {}).get(term) if directory else None


def confirmed_topic_hours(row: Attempt) -> bool:
    if not (row.credit_confirmed and row.evidence and row.resident and row.topic):
        return False
    listing = topic_listing(row.course, row.term)
    return bool(listing and row.credits in listing.hours)


class CreditCitation(Model):
    title: str
    hours: list[int]
    edition: str
    url: str = Field(pattern=r"^https://(?:[\w-]+\.)?kennesaw\.edu/")
    semester: TopicHours | None = Field(default=None, exclude_if=lambda v: v is None)
    business_url: str | None = Field(
        default=None,
        pattern=r"^https://(?:[\w-]+\.)?kennesaw\.edu/",
        exclude_if=lambda v: v is None,
    )
    non_stem_url: str | None = Field(
        default=None,
        pattern=r"^https://(?:[\w-]+\.)?kennesaw\.edu/",
        exclude_if=lambda v: v is None,
    )


def stem_source(course: str, term: str) -> Source | None:
    directory = credit_directory(instruction_year(term))
    if isinstance(directory, PageDirectory):
        entry = directory.entries.get(course)
        return entry.source if entry and entry.non_stem else None
    if directory and (page := directory.manifest.non_stem.get(course)):
        return directory.manifest.source.located(f"{course} / STEM restriction / PDF p. {page}")
    return None


def stem_exclusion(course: str, term: str) -> str | None:
    source = stem_source(course, term)
    return source.url if source else None


def business_only(row: Attempt) -> str | None:
    directory = credit_directory(instruction_year(row.term))
    if isinstance(directory, PageDirectory):
        entry = directory.entries.get(row.course)
        return entry.source.url if entry and entry.business_only else None
    if directory and (page := directory.manifest.business_only.get(row.course)):
        return directory.manifest.source.url.partition("#")[0] + f"#page={page}"
    return None


def directed_study(row: Attempt) -> bool:
    """Use the reviewed list for the term of instruction. A 4400 number is insufficient."""
    year = instruction_year(row.term)
    index = course_directory(year)
    if index:
        return row.course in index.manifest.directed_study
    entry = term_entry(row)
    return bool(entry and DIRECTED.search(entry.title))


def term_entry(row: Attempt) -> Course | CreditEntry | PageEntry | None:
    year = instruction_year(row.term)
    if year not in YEARS:
        return None
    index = credit_directory(year)
    if index and (entry := index.entries.get(row.course)):
        return entry
    try:
        course = catalog(year).courses.get(row.course)
    except UnavailableCatalog:
        return None
    return course if course and course.detail_url else None


def _hours(entry: Course | CreditEntry | PageEntry) -> list[int]:
    if isinstance(entry, CreditEntry | PageEntry):
        return entry.hours
    return sorted({entry.credits, *entry.variable})


def credit_citation(row: Attempt, degree: Edition) -> CreditCitation | None:
    """Resolve one entry; never display another year's citation for open-list credit."""
    spec = degree.courses.get(row.course)
    year = degree.year if spec else instruction_year(row.term)
    entry = spec or term_entry(row)
    if isinstance(entry, PageEntry):
        return CreditCitation(
            title=entry.title,
            hours=entry.hours,
            edition=year,
            url=entry.source.url,
            business_url=business_only(row),
            non_stem_url=stem_exclusion(row.course, row.term),
        )
    if not entry or isinstance(entry, CreditEntry):
        directory = course_directory(year)
        if not directory:
            return None
        heading = entry or directory.manifest.unresolved.get(row.course)
        if not heading:
            return None
        url = directory.manifest.source.url.partition("#")[0] + f"#page={heading.page}"
        return CreditCitation(
            title=heading.title,
            hours=_hours(entry) if entry else [],
            edition=year,
            url=url,
            semester=topic_listing(row.course, row.term),
            business_url=business_only(row),
            non_stem_url=stem_exclusion(row.course, row.term),
        )
    url = entry.detail_url
    if not url:
        return None
    return CreditCitation(title=entry.title, hours=_hours(entry), edition=year, url=url)


def published_hours(row: Attempt, degree: Edition | None = None) -> list[int] | None:
    """Named degree credit has its own explicit value. Open lists use the term of study."""
    spec = degree.courses.get(row.course) if degree else None
    entry = spec or term_entry(row)
    if not spec and confirmed_topic_hours(row):
        return [row.credits]
    return _hours(entry) if entry else None


def credit_issue(row: Attempt, degree: Edition) -> str | None:
    hours = published_hours(row, degree)
    label = f"{row.course} in {row.term} ({row.credits} cr)"
    if hours is not None:
        if row.credits in hours:
            return None
        year = degree.year if row.course in degree.courses else instruction_year(row.term)
        choices = ", ".join(map(str, hours))
        if (
            row.course not in degree.courses
            and row.resident
            and (listing := topic_listing(row.course, row.term))
            and row.credits in listing.hours
        ):
            return (
                f"{label} appears in Owl Express. The catalog lists {choices}. "
                "Enter the topic, record KSU evidence and confirm the awarded hours for this term."
            )
        return (
            f"{label} differs from the {year} catalog. Published hours are {choices}. "
            "Confirm the posted hours with KSU before applying this credit."
        )
    if row.credit_confirmed and row.evidence:
        return None
    return (
        f"{label} has no matching credit entry for {instruction_year(row.term)}. "
        "Confirm the course and hours with KSU and record evidence before applying it directly."
    )
