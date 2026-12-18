"""Student-entered academic records. No names or student identifiers."""

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Sequence
from functools import cache, lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self, TypeVar
from unicodedata import normalize

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    TypeAdapter,
    ValidatorFunctionWrapHandler,
    WrapValidator,
    model_validator,
)

SEASONS = ("Spring", "Summer", "Fall")
LEARNING_SUPPORT = frozenset(
    {"ENGL 0999", "MATH 0989", "MATH 0997", "MATH 0998", "MATH 0999", "STAT 0996"}
)


def transfer_elective(code: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{2,6} [1-4]T\d{2}", code))


def _original_label(value: str) -> str:
    return "".join(c for c in normalize("NFKC", value).upper() if c.isalnum())


def normalize_course(value: object) -> str:
    code = re.fullmatch(
        r"([A-Z]{2,6})\s*([0-4]\d{3}[A-Z]?|[1-4]T\d{2})", str(value).strip().upper()
    )
    if not code or (code[2].startswith("0") and f"{code[1]} {code[2]}" not in LEARNING_SUPPORT):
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
NON_INSTRUCTION = {"K", "T", "EX"}
PASSING_NONLETTERS = NON_INSTRUCTION | {"S", "P"}


def term_number(term: Term) -> int:
    season, year = term.split()
    return int(year) * 3 + SEASONS.index(season)


def term_at(number: int) -> str:
    year, season = divmod(number, 3)
    return f"{SEASONS[season]} {year}"


def academic_year(term: Term) -> int:
    return (term_number(term) - 2) // 3


_Key = TypeVar("_Key")
_Value = TypeVar("_Value")


def _unique_keys(value: object, handler: ValidatorFunctionWrapHandler) -> dict:
    result = handler(value)
    if isinstance(value, dict) and len(value) != len(result):
        raise ValueError("Duplicate entries after normalizing labels. Use one entry per key.")
    return result


UniqueMap = Annotated[dict[_Key, _Value], WrapValidator(_unique_keys)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:-]{1,80}$")]


class ZeroHours(Model):
    active: str
    editions: dict[str, dict[CourseCode, Literal["only", "optional"]]]


@cache
def zero_hours() -> ZeroHours:
    return ZeroHours.model_validate_json(
        (Path(__file__).resolve().parents[2] / "data/zero_hours.json").read_bytes()
    )


@lru_cache(maxsize=8192)
def zero_option(course: str, term: Term) -> Literal["only", "optional"] | None:
    rules = zero_hours()
    start = academic_year(term)
    year = f"{start}-{start + 1}"
    if year > rules.active and year not in rules.editions:
        year = rules.active
    return rules.editions.get(year, {}).get(course)


class RepeatEvidence(Model):
    hours: list[Annotated[int, Field(ge=1, le=18, strict=True)]] = Field(
        min_length=1, max_length=18
    )
    source_id: Identifier
    locator: str = Field(min_length=1)
    condition: str = Field(min_length=1)


REPEAT_POLICIES = json.loads(
    (Path(__file__).resolve().parents[2] / "data/sources/repeatability.json").read_text()
)
REPEATS = TypeAdapter(dict[str, dict[CourseCode, RepeatEvidence]]).validate_python(REPEAT_POLICIES)


class Attempt(Model):
    id: Identifier
    course: CourseCode
    term: Term
    credits: int = Field(ge=0, le=18, strict=True)
    grade: Grade | None = None
    origin: Literal["KSU", "transfer", "exam", "other"] = "KSU"
    status: Literal["completed", "in_progress", "planned"] = "completed"
    topic: str = Field(default="", max_length=100)
    accepted: StrictBool | None = None
    original_course: str = Field(default="", max_length=70)
    evidence: str = Field(default="", max_length=240)
    credit_confirmed: StrictBool = Field(
        default=False,
        description="KSU evidence confirms the course and credit amount for an unlisted entry or a reviewed, term-specific topic award.",
    )
    repeatable: StrictBool = False
    renewal: StrictBool = False
    approved: StrictBool | Literal["C", "B", "A"] = Field(
        default=False,
        description="Highest grade minimum documented for non-letter credit. True means C. False leaves the minimum unconfirmed.",
    )

    @model_validator(mode="after")
    def consistency(self) -> Self:
        if self.status == "completed" and self.grade is None:
            raise ValueError("Completed attempts need a grade")
        if self.credits == 0 and self.grade != "V" and not zero_option(self.course, self.term):
            raise ValueError("Zero hours need a matching catalog option or an audited grade V")
        if transfer_elective(self.course):
            if self.origin not in {"exam", "transfer"}:
                raise ValueError("Use transfer or exam for an elective posting")
            if (
                self.course.endswith("T00")
                and self.credit_confirmed
                and not _original_label(self.original_course)
            ):
                raise ValueError("Identify the original course or exam for this elective posting")
        if self.origin == "KSU" and self.accepted is False:
            raise ValueError("Use the posted KSU grade for a KSU attempt")
        if self.credit_confirmed and not self.evidence:
            raise ValueError("Document KSU's confirmation of the course and credit amount")
        if (self.repeatable or self.approved or self.renewal) and not self.evidence:
            raise ValueError("Document the approval, renewal or repeat policy")
        if self.approved and self.grade not in PASSING_NONLETTERS:
            raise ValueError("Grade approval applies only to passing non-letter credit")
        if self.repeatable and not self.topic:
            raise ValueError("Identify the distinct repeatable topic")
        if self.repeatable and not self.repeat_credit:
            raise ValueError(
                "This course and term lack a matching repeatable credit entry. "
                "Leave repeatable credit unchecked and confirm with KSU."
            )
        return self

    @property
    def repeat_credit(self) -> bool:
        if not self.repeatable:
            return False
        year = academic_year(self.term)
        policy = REPEATS.get(f"{year}-{year + 1}", {}).get(self.course)
        return bool(policy and self.credits in policy.hours and self.topic and self.evidence)

    @property
    def resident(self) -> bool:
        return self.origin == "KSU"

    @property
    def learning_support(self) -> bool:
        return self.course in LEARNING_SUPPORT

    @property
    def noncredit(self) -> bool:
        return self.credits == 0 or zero_option(self.course, self.term) == "only"

    @property
    def gpa_bearing(self) -> bool:
        return (
            self.resident
            and not self.learning_support
            and self.grade in POINTS
            and not self.noncredit
        )

    @property
    def shows_enrollment(self) -> bool:
        """Evidence of KSU enrollment for the recorded or projected term."""
        return self.resident and self.grade not in NON_INSTRUCTION and self.grade != "NA"

    @property
    def instruction(self) -> bool:
        return (
            self.resident
            and self.grade not in NON_INSTRUCTION
            and not self.renewal
            and not self.noncredit
        )

    @property
    def grade_strength(self) -> int:
        """Compare grade floors without giving non-letter credit any quality points."""
        if self.grade in POINTS:
            return POINTS[self.grade]
        if self.grade in PASSING_NONLETTERS and self.approved:
            return POINTS["C" if self.approved is True else self.approved]
        return 0

    @property
    def exam_credit(self) -> bool:
        return self.origin == "exam" or self.grade in {"K", "EX"}

    @property
    def replacement_floor(self) -> int:
        """A completed C supersedes duplicate exam credit, even with a higher approval."""
        return POINTS["C"] if self.exam_credit else self.grade_strength

    @property
    def credit_rank(self) -> tuple[int, bool, int, int, bool, int, int, str]:
        return (
            self.replacement_floor,
            not self.exam_credit,
            self.credits if self.exam_credit else 0,
            self.grade_strength,
            self.instruction,
            term_number(self.term),
            -self.credits,
            self.id,
        )

    @property
    def recognized(self) -> bool:
        return self.resident or self.accepted is True

    @property
    def key(self) -> str:
        if self.course.endswith("T00") and self.credit_confirmed and self.original_course:
            # Distinct awards can share this code. Keep student-entered descriptions
            # out of solver variable names.
            label = hashlib.sha256(_original_label(self.original_course).encode()).hexdigest()
            return f"{self.course}/{label}"
        if not self.repeat_credit:
            return self.course
        topic = normalize("NFC", " ".join(self.topic.split()).casefold())
        return f"{self.course}/{topic}"

    @property
    def level(self) -> int:
        return int(self.course.split()[1][0]) * 1000

    @property
    def earned(self) -> bool:
        return (
            self.status == "completed"
            and self.recognized
            and not self.learning_support
            and not self.noncredit
            and (
                not transfer_elective(self.course) or bool(self.credit_confirmed and self.evidence)
            )
            and (self.grade in {"A", "B", "C", "D"} or self.grade in PASSING_NONLETTERS)
        )


GpaBasis = Literal["institutional", "cumulative"]
DEPARTMENT_GPA = frozenset({"CS 4493", "CSE 4983"})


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
        "topic",
        "duplicate",
    ]
    courses: list[CourseCode] = Field(default_factory=list, max_length=10)
    substitutes_for: list[CourseCode] = Field(default_factory=list, max_length=10)
    rule: str = Field(default="", max_length=90)
    crn: Identifier | None = Field(default=None, exclude_if=lambda v: v is None)
    catalog_year: str | None = Field(
        default=None, pattern=r"^20\d\d-20\d\d$", exclude_if=lambda v: v is None
    )
    status: Literal["documented", "pending", "hypothetical"] = "pending"
    evidence: str = Field(default="", max_length=300)
    start: Term | None = None
    until: Term | None = None
    topic: str = Field(default="", max_length=100)
    credits: int | None = Field(default=None, ge=1, le=30, strict=True)
    gpa_basis: GpaBasis | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def scope(self) -> Self:
        if self.gpa_basis and (
            self.kind != "permission"
            or self.crn
            or len(self.courses) != 1
            or self.courses[0] not in DEPARTMENT_GPA
        ):
            raise ValueError("Specify the department GPA basis for CS 4493 or CSE 4983 alone")
        if self.catalog_year:
            first, last = map(int, self.catalog_year.split("-"))
            if last != first + 1:
                raise ValueError("Use consecutive years for one catalog")
            if self.kind not in {"degree", "progression", "waiver", "topic"}:
                raise ValueError("Only a degree decision may specify a catalog year")
        if self.crn and (
            self.kind != "permission"
            or len(self.courses) != 1
            or not self.start
            or self.start != self.until
        ):
            raise ValueError("A section permission needs one course, its CRN and one term")
        if self.kind in {"waiver", "overload"} and (
            self.courses or self.substitutes_for or self.topic
        ):
            raise ValueError("This decision cannot have course or topic limits")
        if self.kind in {"repeat", "overload"} and self.rule:
            raise ValueError("This decision cannot be limited to a specific rule")
        if self.kind in {"waiver", "repeat", "permission", "pairing"} and (
            self.substitutes_for or self.credits is not None
        ):
            raise ValueError("Enter credit limits or substitutions separately from this decision")
        if self.kind == "progression" and (
            self.credits is not None or self.topic or self.substitutes_for
        ):
            raise ValueError("Limit a progression decision by catalog, rule, courses and terms")
        if self.status == "documented" and not self.evidence:
            raise ValueError("Documented decisions require evidence")
        if self.start and self.until and term_number(self.until) < term_number(self.start):
            raise ValueError("Approval end precedes its start")
        if any(len(values) != len(set(values)) for values in (self.courses, self.substitutes_for)):
            raise ValueError("List each course once on each side of a decision")
        if self.kind in {"degree", "prerequisite"} and not (self.courses and self.substitutes_for):
            raise ValueError("Specify both sides of the substitution")
        if self.kind == "duplicate" and (
            len(self.courses) != 2
            or self.substitutes_for
            or self.rule
            or self.topic
            or self.credits is not None
            or self.start
            or self.until
        ):
            raise ValueError(
                "List the retained code first and its duplicate second, with no other limits"
            )
        if self.kind == "topic" and (
            not self.topic.strip()
            or not self.rule.strip()
            or len(self.courses) != 1
            or self.substitutes_for
            or self.credits is not None
        ):
            raise ValueError("Identify one course, its specific topic and the concentration rule")
        if self.kind == "waiver" and self.rule.startswith("minimum."):
            raise ValueError("A requirement waiver cannot reduce the 120-hour minimum")
        if self.kind == "waiver" and not self.rule:
            raise ValueError("Identify the waived requirement")
        if self.kind == "overload" and not (
            self.credits and self.start and self.start == self.until
        ):
            raise ValueError("Overload approvals require one term and a credit limit")
        if self.kind in {"repeat", "permission", "progression", "pairing"} and not self.courses:
            raise ValueError("Specify which courses received approval")
        return self

    @property
    def compatible_levels(self) -> bool:
        """Section 2.5 applies when one course is used as a substitute for another."""
        return self.kind not in {"degree", "prerequisite"} or all(
            abs(int(source.split()[1][0]) - int(target.split()[1][0])) <= 1
            for source in self.courses
            for target in self.substitutes_for
        )

    @property
    def level_issue(self) -> str | None:
        if self.compatible_levels:
            return None
        return (
            "Registration §2.5 limits course substitutions to one level. "
            f"Confirm the mapping from {', '.join(self.courses)} to {', '.join(self.substitutes_for)} "
            "with KSU. Enter independent decisions separately."
        )

    def active(self, term: str, year: str | None = None) -> bool:
        return (
            self.status == "documented"
            and (not self.catalog_year or self.catalog_year == year)
            and (not self.start or term_number(self.start) <= term_number(term))
            and (not self.until or term_number(self.until) >= term_number(term))
        )


Legislative = Literal["US history", "Georgia history", "US Constitution", "Georgia Constitution"]


def duplicate_codes(approvals: Sequence[Approval]) -> dict[str, str]:
    """Map the suppressed code to the one retained if both earn credit."""
    return {
        a.courses[1]: a.courses[0]
        for a in approvals
        if a.kind == "duplicate" and a.status == "documented"
    }


def validate_identities(rows: list[Attempt], approvals: Sequence[Approval] = ()):
    paired = [
        code
        for a in approvals
        if a.kind == "duplicate" and a.status == "documented"
        for code in a.courses
    ]
    if len(set(paired)) != len(paired):
        raise ValueError("A course may appear in only one documented duplicate-credit decision")
    if any(row.repeat_credit and row.course in paired for row in rows):
        raise ValueError("Confirm repeatable topics separately from duplicate course codes")
    awards = defaultdict(list)
    for row in rows:
        if row.course.endswith("T00") and row.credit_confirmed:
            awards[row.course].append(row)
    if awards.keys() & set(paired):
        raise ValueError("Confirm T00 awards individually before recording a duplicate course code")
    for decision in approvals:
        if decision.kind not in {"degree", "prerequisite"} or decision.status != "documented":
            continue
        for code in awards.keys() & set(decision.courses):
            if len({row.key for row in awards[code]}) <= 1:
                continue
            matched = {
                row.key for row in awards[code] if row.topic.casefold() == decision.topic.casefold()
            }
            if not decision.topic or len(matched) != 1:
                raise ValueError(f"Use a matching topic to identify one {code} elective award")
    if len({row.id for row in rows}) != len(rows):
        raise ValueError("Every attempt needs a unique ID")
    split = {row.course for row in rows if row.repeat_credit}
    if any(row.course in split and not row.repeat_credit for row in rows):
        raise ValueError("Identify the repeatable topic and evidence on every attempt")


class Record(Model):
    attempts: list[Attempt] = Field(default_factory=list, max_length=300)
    approvals: list[Approval] = Field(default_factory=list, max_length=100)
    legislative: list[Legislative] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        validate_identities(self.attempts, self.approvals)
        return self
