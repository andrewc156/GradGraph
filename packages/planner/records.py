"""Student-entered academic records. No names or student identifiers."""

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

SEASONS = ("Spring", "Summer", "Fall")


def normalize_course(value: object) -> str:
    code = re.fullmatch(r"([A-Z]{2,6})\s*([1-4]\d{3}[A-Z]?)", str(value).strip().upper())
    if not code:
        raise ValueError("Enter a course code such as CSE 1321L")
    return f"{code[1]} {code[2]}"


def normalize_term(value: object) -> str:
    term = re.fullmatch(r"(Spring|Summer|Fall)\s*((?:19|20)\d\d)", str(value).strip().title())
    if not term:
        raise ValueError("Enter a term such as Spring 2027")
    return f"{term[1]} {term[2]}"


CourseCode = Annotated[str, BeforeValidator(normalize_course)]
Term = Annotated[str, BeforeValidator(normalize_term)]
Grade = Literal[
    "A",
    "B",
    "C",
    "D",
    "F",
    "WF",
    "W",
    "WM",
    "W#",
    "I",
    "IP",
    "NR",
    "NA",
    "S",
    "U",
    "V",
    "K",
    "T",
    "EX",
    "P",
]
Letter = Literal["A", "B", "C", "D", "F"]
POINTS = {"A": 4, "B": 3, "C": 2, "D": 1, "F": 0, "WF": 0}


def term_number(term: Term) -> int:
    season, year = term.split()
    return int(year) * 3 + SEASONS.index(season)


def term_at(number: int) -> str:
    year, season = divmod(number, 3)
    return f"{SEASONS[season]} {year}"


def academic_year(term: Term) -> int:
    return (term_number(term) - 2) // 3


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:-]{1,80}$")]


class Attempt(Model):
    id: Identifier
    course: CourseCode
    term: Term
    credits: int = Field(ge=1, le=18, strict=True)
    grade: Grade | None = None
    origin: Literal["KSU", "transfer", "exam", "other"] = "KSU"
    status: Literal["completed", "in_progress", "planned"] = "completed"
    topic: str = Field(default="", max_length=100)
    accepted: bool | None = None
    original_course: str = Field(default="", max_length=70)
    evidence: str = Field(default="", max_length=240)
    repeatable: bool = False
    renewal: bool = False
    approved: bool = False

    @model_validator(mode="after")
    def consistency(self) -> Self:
        if self.status == "completed" and self.grade is None:
            raise ValueError("Completed attempts need a grade")
        if self.origin == "KSU" and self.accepted is False:
            raise ValueError("Use the posted KSU grade for a KSU attempt")
        if (self.repeatable or self.approved or self.renewal) and not self.evidence:
            raise ValueError("Document the approval, renewal or repeat policy")
        if self.repeatable and not self.topic:
            raise ValueError("Identify the distinct repeatable topic")
        return self

    @property
    def resident(self) -> bool:
        return self.origin == "KSU"

    @property
    def recognized(self) -> bool:
        return self.resident or self.accepted is True

    @property
    def key(self) -> str:
        return f"{self.course}/{self.topic.casefold()}" if self.repeatable else self.course

    @property
    def level(self) -> int:
        return int(self.course.split()[1][0]) * 1000

    @property
    def earned(self) -> bool:
        return (
            self.status == "completed"
            and self.recognized
            and self.grade in {"A", "B", "C", "D", "K", "T", "S", "P", "EX"}
        )


class Approval(Model):
    kind: Literal[
        "degree",
        "prerequisite",
        "waiver",
        "overload",
        "repeat",
        "permission",
        "pairing",
        "progression",
    ]
    courses: list[CourseCode] = Field(default_factory=list, max_length=10)
    substitutes_for: list[CourseCode] = Field(default_factory=list, max_length=10)
    rule: str = Field(default="", max_length=90)
    status: Literal["documented", "pending", "hypothetical"] = "pending"
    evidence: str = Field(default="", max_length=300)
    start: Term | None = None
    until: Term | None = None
    topic: str = Field(default="", max_length=100)
    credits: int | None = Field(default=None, ge=1, le=30)

    @model_validator(mode="after")
    def scope(self) -> Self:
        if self.status == "documented" and not self.evidence:
            raise ValueError("Documented decisions require evidence")
        if self.start and self.until and term_number(self.until) < term_number(self.start):
            raise ValueError("Approval end precedes its start")
        if self.kind in {"degree", "prerequisite"} and not (self.courses and self.substitutes_for):
            raise ValueError("Specify both sides of the substitution")
        if self.kind == "waiver" and not self.rule:
            raise ValueError("Identify the waived requirement")
        if self.kind == "overload" and not (
            self.credits and self.start and self.start == self.until
        ):
            raise ValueError("Overload approvals require one term and a credit limit")
        if self.kind in {"repeat", "permission", "progression", "pairing"} and not self.courses:
            raise ValueError("Specify which courses received approval")
        return self

    def active(self, term: str) -> bool:
        return (
            self.status == "documented"
            and (not self.start or term_number(self.start) <= term_number(term))
            and (not self.until or term_number(self.until) >= term_number(term))
        )


Legislative = Literal["US history", "Georgia history", "US Constitution", "Georgia Constitution"]


class Record(Model):
    attempts: list[Attempt] = Field(default_factory=list, max_length=300)
    approvals: list[Approval] = Field(default_factory=list, max_length=100)
    legislative: list[Legislative] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        if len({row.id for row in self.attempts}) != len(self.attempts):
            raise ValueError("Every attempt needs a unique ID")
        return self
