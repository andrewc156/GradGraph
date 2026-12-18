"""Degree requirements and public evidence, independent of registration dates."""

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import parse_qs, urlsplit

from pydantic import Field, model_validator

from .records import LEARNING_SUPPORT, CourseCode, Identifier, Model

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CURRENT = "2026-2027"  # Active registration and graduation policy snapshot.


class Archive(Model):
    url: str = Field(pattern=r"^https://(?:campus|soar)\.kennesaw\.edu/")
    bs_cs_pdf_pages_1_based_inclusive: tuple[int, int]


class IndexRow(Model):
    academic_year: str = Field(pattern=r"^20\d\d-20\d\d$")
    catoid: int = Field(gt=0, strict=True)
    poid: int = Field(gt=0, strict=True)
    bs_cs_url: str
    general_education_url: str
    academic_policies_index_url: str
    pdf_fallback: Archive | None
    expected_general_education_framework: Literal["areas_a_to_e", "core_impacts"]
    expected_program_hours: Literal[120]
    expected_bucket_hours: dict[str, int]
    review_checkpoint: str

    @model_validator(mode="after")
    def validate_links(self) -> Self:
        start, end = map(int, self.academic_year.split("-"))
        if end != start + 1:
            raise ValueError("Expected consecutive years")
        hours = self.expected_bucket_hours
        base = {"general_education", "field", "major", "free"}
        if (
            hours.keys()
            not in (
                base | {"major_electives_or_concentration"},
                base | {"additional", "major_electives"},
            )
            or sum(hours.values()) != self.expected_program_hours
            or min(hours.values()) <= 0
        ):
            raise ValueError("Check program and bucket totals")
        if self.pdf_fallback:
            first, last = self.pdf_fallback.bs_cs_pdf_pages_1_based_inclusive
            if not 1 <= first <= last:
                raise ValueError("Invalid degree page range")
        for link in (self.bs_cs_url, self.general_education_url, self.academic_policies_index_url):
            url = urlsplit(link)
            query = parse_qs(url.query)
            if (
                url.scheme != "https"
                or url.netloc != "catalog.kennesaw.edu"
                or query.get("catoid") != [str(self.catoid)]
                or url.path not in {"/content.php", "/preview_program.php"}
            ):
                raise ValueError("Check the catalog edition and URL")
        program = urlsplit(self.bs_cs_url)
        if program.path != "/preview_program.php" or parse_qs(program.query).get("poid") != [
            str(self.poid)
        ]:
            raise ValueError("Check the BSCS program URL")
        return self


def read_inventory(extra: Path = DATA / "sources" / "inventory") -> dict[str, dict]:
    """Extend the original index without changing policy or replacing a year."""
    entries = json.loads((ROOT / "GradGraph_KSU_Catalogs.json").read_text())["catalogs"]
    for path in sorted(extra.glob("*.json")):
        entry = IndexRow.model_validate_json(path.read_bytes())
        if path.stem != entry.academic_year:
            raise ValueError("Catalog year does not match the inventory filename")
        entries.append(entry)
    rows = {}
    for raw in entries:
        item = IndexRow.model_validate(raw)
        if item.academic_year in rows:
            raise ValueError("Duplicate catalog edition")
        rows[item.academic_year] = item.model_dump(mode="json")
    return dict(sorted(rows.items()))


EDITIONS = read_inventory()
YEARS = tuple(EDITIONS)
Branch = Literal["general", "ai", "data", "cyber"]
PATHS: dict[Branch, str] = {
    "general": "General electives",
    "ai": "Artificial Intelligence",
    "data": "Data Science",
    "cyber": "Cyber and Network Security",
}
Group = Literal["core", "field", "major", "additional", "electives", "free"]


class Source(Model):
    source_id: Identifier
    url: str = Field(
        pattern=(
            r"^https://(?:(?:[\w-]+\.)?kennesaw\.edu/|"
            r"pxl-usgedu\.terminalfour\.net/prod01/channel_4/media/usg/advisory-committees/"
            r"minutes/ActionsTaken[A-Za-z0-9_-]+\.pdf(?:#page=[1-9][0-9]*)?$)"
        )
    )
    edition: str
    locator: str
    retrieved_at: str | None
    content_hash: str | None = Field(pattern="^[0-9a-f]{64}$")
    effective_from: str
    effective_until: str
    review_state: Literal["checked", "partial", "unavailable", "conflict"]
    format: str
    finding: str

    def located(self, locator: str | None = None) -> Self:
        """Link to the first cited page, replacing any broader catalog reference."""
        location = locator or self.locator
        page = re.search(r"PDF pp?\. (\d+)", location)
        if self.format != "PDF" or not page:
            return self
        url = self.url.partition("#")[0] + "#page=" + page[1]
        return self.model_copy(update={"url": url, "locator": location})

    @model_validator(mode="after")
    def evidence(self) -> Self:
        if self.review_state != "unavailable" and not (self.content_hash and self.retrieved_at):
            raise ValueError("A reviewed source needs a dated digest")
        if urlsplit(self.url).netloc == "pxl-usgedu.terminalfour.net" and not (
            self.source_id.startswith("usg.actions.") and self.format == "PDF"
        ):
            raise ValueError("USG actions can only support a council decision")
        return self


def course_id(url: str, year: str, code: str) -> int:
    """Read the Acalog course identity for either public course display."""
    parts = urlsplit(url)
    query = parse_qs(parts.query, keep_blank_values=True)
    value = query.get("coid", [])
    if not (
        parts.scheme == "https"
        and parts.netloc == "catalog.kennesaw.edu"
        and parts.path in {"/preview_course.php", "/preview_course_nopop.php"}
        and query.get("catoid") == [str(EDITIONS[year]["catoid"])]
        and len(value) == 1
        and value[0].isascii()
        and value[0].isdecimal()
        and int(value[0]) > 0
    ):
        raise ValueError(f"Wrong course URL or catalog for {code}")
    return int(value[0])


class CourseEntry(Model):
    title: str = Field(min_length=1, max_length=240)
    hours: list[int] = Field(min_length=1, max_length=18)
    source_id: str
    page: int | None = Field(default=None, ge=1)


class CourseDirectory(Model):
    sources: dict[str, Source]
    entries: dict[CourseCode, CourseEntry]


class Course(Model):
    code: CourseCode
    title: str
    credits: int = Field(ge=1, le=18)
    variable: list[int] = Field(default_factory=list)
    permission: bool = False
    repeatable: bool = False
    detail_url: str | None = Field(
        default=None,
        pattern=r"^https://(?:[\w-]+\.)?kennesaw\.edu/",
        exclude_if=lambda x: x is None,
    )
    listed_title: str | None = Field(default=None, exclude_if=lambda x: x is None)


class ReviewLead(Model):
    trigger: Literal["unmet", "applied"] = Field(
        default_factory=lambda: "unmet", exclude_if=lambda value: value == "unmet"
    )
    courses: list[CourseCode] = Field(min_length=1)
    rule: Identifier
    source_id: Identifier
    question: str


class LabRoute(Model):
    """One four-hour choice plus three distinct additional one-hour components."""

    four_hour: list[list[CourseCode]] = Field(min_length=1)
    one_hour: list[CourseCode] = Field(min_length=3)


class CoreGuidance(Model):
    """Recommended course groups. The corresponding rule defines all eligible choices."""

    source_id: Identifier
    text: str = Field(min_length=1, max_length=600)
    groups: list[list[CourseCode]] = Field(min_length=1)
    choose: int = Field(gt=0, strict=True)

    @model_validator(mode="after")
    def distinct_groups(self) -> Self:
        codes = [code for group in self.groups for code in group]
        if not all(self.groups) or len(self.groups) < self.choose or len(set(codes)) != len(codes):
            raise ValueError("Check the number and membership of recommended groups")
        return self


class Rule(Model):
    id: Identifier
    group: Group
    title: str
    operator: Literal["course", "any_of", "sequence", "credits_from", "carryover"]
    hours: int = Field(gt=0, le=120)
    waiver_hours: dict[Identifier, Annotated[int, Field(gt=0, le=42, strict=True)]] = Field(
        default_factory=dict, exclude_if=lambda v: not v
    )
    grade: Literal["B", "C", "D"]
    courses: list[CourseCode] = Field(default_factory=list)
    bundles: list[list[CourseCode]] = Field(default_factory=list)
    lab_route: LabRoute | None = Field(default=None, exclude_if=lambda route: route is None)
    donor: str | None = None
    min_cs: int = 0
    max_other: int | None = None
    count: int | None = None
    topic_for: list[CourseCode] = Field(default_factory=list)
    guidance: CoreGuidance | None = Field(default=None, exclude_if=lambda value: value is None)
    source_id: Identifier
    program_source_id: Identifier | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    grade_source_id: Identifier | None = Field(default=None, exclude_if=lambda value: value is None)
    locator: str

    @model_validator(mode="after")
    def shape(self) -> Self:
        if self.waiver_hours:
            if (
                self.group != "free"
                or self.operator != "credits_from"
                or sum(self.waiver_hours.values()) > self.hours
            ):
                raise ValueError("Check the flexible hours after waivers")
        elif self.hours > 42:
            raise ValueError("Check the published requirement hours")
        if self.guidance and (
            self.group != "core"
            or self.operator not in {"course", "any_of", "sequence"}
            or any(set(group) - self.candidates for group in self.guidance.groups)
        ):
            raise ValueError("A program recommendation needs eligible core courses")
        if self.operator == "course" and len(self.courses) != 1:
            raise ValueError(f"Missing single course in {self.id}")
        if self.operator == "any_of" and not self.courses:
            raise ValueError(f"Empty choice in {self.id}")
        if self.operator == "sequence" and (not self.bundles or not all(self.bundles)):
            raise ValueError(f"Missing sequence in {self.id}")
        if self.operator == "carryover" and (not self.donor or self.hours != 1 or not self.courses):
            raise ValueError(f"Missing donor in {self.id}")
        return self

    @property
    def candidates(self) -> set[str]:
        return set(self.courses).union(*self.bundles)

    def accepts(self, code: str) -> bool:
        return code not in LEARNING_SUPPORT and (
            self.group == "free" or code in self.candidates or (self.min_cs > 0 and upper_cs(code))
        )


def upper_cs(code: str) -> bool:
    return bool(re.fullmatch(r"CS [34]\d{3}[A-Z]?", code))


class Edition(Model):
    version: str
    year: str
    program: Literal["Computer Science, B.S."]
    institution: Literal["Kennesaw State University"]
    level: Literal["Undergraduate"]
    framework: Literal["areas_a_to_e", "core_impacts"]
    rules: list[Rule]
    pathways: dict[Branch, list[Rule]]
    courses: dict[CourseCode, Course]
    exclusions: list[list[CourseCode]]
    sources: list[Source]
    notes: list[str]
    coverage: dict[str, str]
    progression: list[CourseCode]
    recommendations: list[str]
    cautions: dict[CourseCode, str] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    review_leads: list[ReviewLead] = Field(default_factory=list)
    cumulative_minimum: bool = False

    def requirements(self, path: Branch) -> list[Rule]:
        if path not in self.pathways:
            raise ValueError(f"{PATHS[path]} was not available in {self.year}")
        return self.rules + self.pathways[path]

    @model_validator(mode="after")
    def consistency(self) -> Self:
        source_ids = {s.source_id for s in self.sources}
        if len(source_ids) != len(self.sources):
            raise ValueError("Duplicate evidence identifier")
        rule_ids = {r.id for path in self.pathways for r in self.requirements(path)}
        for lead in self.review_leads:
            if lead.rule not in rule_ids or lead.source_id not in source_ids:
                raise ValueError("Review question needs a valid rule and source")
            if lead.trigger == "applied" and not any(
                r.id == lead.rule and set(lead.courses) <= r.candidates
                for path in self.pathways
                for r in self.requirements(path)
            ):
                raise ValueError("An applied credit question must name eligible courses")
        if self.year not in YEARS or "general" not in self.pathways:
            raise ValueError("Unrecognized BSCS edition")
        if self.cautions.keys() - self.courses.keys():
            raise ValueError("Unknown course in degree advising guidance")
        if any(code != v.code for code, v in self.courses.items()):
            raise ValueError("Course key mismatch")
        if any(s.edition != self.year for s in self.sources):
            raise ValueError("Source edition mismatch")
        for branch in self.pathways:
            rules = self.requirements(branch)
            ids = {r.id for r in rules}
            if len(ids) != len(rules) or sum(r.hours for r in rules) != 120:
                raise ValueError(f"Check {branch} total and unique rule IDs")
            if any(r.waiver_hours or r.id.startswith("minimum.") for r in rules):
                raise ValueError("A published degree cannot include a personal waiver")
            donors = [r.donor for r in rules if r.donor]
            if len(set(donors)) != len(donors):
                raise ValueError("A surplus hour can only have one recipient")
            for r in rules:
                if (
                    r.source_id not in source_ids
                    or (r.grade_source_id and r.grade_source_id not in source_ids)
                    or (r.program_source_id and r.program_source_id not in source_ids)
                    or (r.guidance and r.guidance.source_id not in source_ids)
                    or r.candidates - self.courses.keys()
                    or (r.donor and r.donor not in ids)
                ):
                    raise ValueError(f"Missing reference for {r.id}")
                if r.lab_route:
                    route = r.lab_route
                    if (
                        r.operator != "sequence"
                        or r.hours != 7
                        or len(set(route.one_hour)) != len(route.one_hour)
                        or not set(route.one_hour) <= r.candidates
                        or any(self.courses[c].credits != 1 for c in route.one_hour)
                        or any(
                            not set(option) <= r.candidates
                            or len(set(option)) != len(option)
                            or sum(self.courses[c].credits for c in option) != 4
                            for option in route.four_hour
                        )
                    ):
                        raise ValueError("Check the four-hour lab and additional credits")
                if r.donor:
                    origin = next(other for other in rules if other.id == r.donor)
                    if origin.donor or not r.candidates <= origin.candidates:
                        raise ValueError(f"Incorrect carryover source for {r.id}")
        return self


class UnavailableCatalog(ValueError):
    """An indexed edition cannot be used until its local evidence is restored."""


def edition_version(facts: dict, edition: Edition) -> str:
    revision = [facts, edition.model_dump(mode="json", exclude={"version"})]
    return hashlib.sha256(json.dumps(revision, sort_keys=True).encode()).hexdigest()[:16]


@lru_cache(maxsize=len(YEARS))
def catalog(year: str) -> Edition:
    if year not in YEARS:
        raise ValueError("Choose an edition in the BSCS source inventory")
    try:
        data = Edition.model_validate_json((DATA / "catalogs" / year / "degree.json").read_bytes())
        facts = json.loads((DATA / "sources" / "editions" / f"{year}.json").read_bytes())
    except (OSError, ValueError) as exc:
        raise UnavailableCatalog(
            f"The {year} catalog or its evidence is unavailable. Check the original catalog."
        ) from exc
    if data.year != year or data.version != edition_version(facts, data):
        raise UnavailableCatalog(
            f"The {year} catalog does not match its local evidence. Review and rebuild this edition."
        )
    return data


class PolicySource(Source):
    """Current policy evidence remains usable independently of any degree file."""

    exclusions: list[tuple[CourseCode, CourseCode]] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    review_pairs: list[tuple[CourseCode, CourseCode]] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    cautions: list[CourseCode] = Field(default_factory=list, exclude_if=lambda v: not v)

    def citation(self) -> Source:
        return Source.model_validate(self.model_dump(include=set(Source.model_fields)))

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if self.review_pairs and (
            self.review_state != "checked" or any(a == b for a, b in self.review_pairs)
        ):
            raise ValueError("A review prompt needs a checked source and distinct courses")
        if self.exclusions or self.cautions:
            if self.edition != CURRENT or self.review_state != "checked":
                raise ValueError("A credit policy needs reviewed current evidence")
            if any(a == b for a, b in self.exclusions):
                raise ValueError("An exclusion needs two distinct courses")
        return self


def credit_conflicts(edition: Edition | None = None):
    """Group a separately excluded lab pair with the corresponding lecture pair."""
    pairs = {tuple(sorted(pair)) for s in policy_sources() for pair in s.exclusions}
    if edition:
        pairs.update(tuple(sorted(pair)) for pair in edition.exclusions)
    for a, b in sorted(pairs):
        if a.endswith("L") and b.endswith("L") and (a[:-1], b[:-1]) in pairs:
            continue
        if (a + "L", b + "L") in pairs:
            yield (a, a + "L"), (b, b + "L")
        else:
            yield (a,), (b,)


def excluded_credit(edition: Edition, course: str, held: set[str]) -> list[str]:
    """Courses on the opposite side of a published credit restriction."""
    others = set()
    for left, right in credit_conflicts(edition):
        if course in left:
            others.update(right)
        if course in right:
            others.update(left)
    return sorted(held & others)


@lru_cache(maxsize=1)
def policy_sources() -> tuple[PolicySource, ...]:
    try:
        policies = json.loads((DATA / "sources" / "policy.json").read_text())
        sources = tuple(PolicySource.model_validate(item).located() for item in policies)
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError("Current academic policy evidence is unavailable or invalid.") from exc
    if len({s.source_id for s in sources}) != len(sources) or not any(
        s.exclusions for s in sources
    ):
        raise ValueError("Check the current academic policy evidence.")
    return sources
