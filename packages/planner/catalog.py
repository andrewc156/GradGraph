"""Degree requirements and public evidence, independent of registration dates."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from .records import CourseCode, Identifier, Model

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
YEARS = tuple(f"{year}-{year + 1}" for year in range(2016, 2027))
CURRENT = YEARS[-1]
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
    url: str = Field(pattern=r"^https://(?:[\w-]+\.)?kennesaw\.edu/")
    edition: str
    locator: str
    retrieved_at: str | None
    content_hash: str | None = Field(pattern="^[0-9a-f]{64}$")
    effective_from: str
    effective_until: str
    review_state: Literal["checked", "partial", "unavailable", "conflict"]
    format: str
    finding: str

    @model_validator(mode="after")
    def evidence(self) -> Self:
        if self.review_state != "unavailable" and not (self.content_hash and self.retrieved_at):
            raise ValueError("A reviewed source needs a dated digest")
        return self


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
    courses: list[CourseCode] = Field(min_length=1)
    rule: Identifier
    source_id: Identifier
    question: str


class Rule(Model):
    id: Identifier
    group: Group
    title: str
    operator: Literal["course", "any_of", "sequence", "credits_from", "carryover"]
    hours: int = Field(gt=0, le=42)
    grade: Literal["B", "C", "D"]
    courses: list[CourseCode] = Field(default_factory=list)
    bundles: list[list[CourseCode]] = Field(default_factory=list)
    donor: str | None = None
    min_cs: int = 0
    max_other: int | None = None
    count: int | None = None
    topic_for: list[CourseCode] = Field(default_factory=list)
    source_id: Identifier
    locator: str

    @model_validator(mode="after")
    def shape(self) -> Self:
        if self.operator == "course" and len(self.courses) != 1:
            raise ValueError(f"Missing single course in {self.id}")
        if self.operator == "any_of" and not self.courses:
            raise ValueError(f"Empty choice in {self.id}")
        if self.operator == "sequence" and (not self.bundles or not all(self.bundles)):
            raise ValueError(f"Missing sequence in {self.id}")
        if self.operator == "carryover" and (not self.donor or self.hours != 1):
            raise ValueError(f"Missing donor in {self.id}")
        return self

    @property
    def candidates(self) -> set[str]:
        return set(self.courses).union(*self.bundles)

    def accepts(self, code: str) -> bool:
        return (
            self.group == "free" or code in self.candidates or (self.min_cs > 0 and upper_cs(code))
        )


def upper_cs(code: str) -> bool:
    return code.startswith(("CS 3", "CS 4"))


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
        if self.year not in YEARS or "general" not in self.pathways:
            raise ValueError("Unrecognized BSCS edition")
        if any(code != v.code for code, v in self.courses.items()):
            raise ValueError("Course key mismatch")
        if any(s.edition != self.year for s in self.sources):
            raise ValueError("Source edition mismatch")
        for branch in self.pathways:
            rules = self.requirements(branch)
            ids = {r.id for r in rules}
            if len(ids) != len(rules) or sum(r.hours for r in rules) != 120:
                raise ValueError(f"Check {branch} total and unique rule IDs")
            for r in rules:
                if (
                    r.source_id not in source_ids
                    or r.candidates - self.courses.keys()
                    or (r.donor and r.donor not in ids)
                ):
                    raise ValueError(f"Missing reference for {r.id}")
        return self


@lru_cache(maxsize=11)
def catalog(year: str) -> Edition:
    if year not in YEARS:
        raise ValueError("Choose a catalog from 2016-2017 through 2026-2027")
    data = Edition.model_validate_json((DATA / "catalogs" / year / "degree.json").read_bytes())
    if data.year != year:
        raise ValueError("Wrong edition in catalog file")
    return data


def credit_conflicts(edition: Edition):
    """Group a separately excluded lab pair with the corresponding lecture pair."""
    pairs = {tuple(pair) for pair in [*edition.exclusions, *catalog(CURRENT).exclusions]}
    for a, b in sorted(pairs):
        if a.endswith("L") and b.endswith("L") and (a[:-1], b[:-1]) in pairs:
            continue
        if (a + "L", b + "L") in pairs:
            yield (a, a + "L"), (b, b + "L")
        else:
            yield (a,), (b,)


@lru_cache(maxsize=1)
def policy_sources() -> tuple[Source, ...]:
    import json

    policies = json.loads((DATA / "sources" / "policy.json").read_text())
    return tuple(Source.model_validate(item) for item in policies)
