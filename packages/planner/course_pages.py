"""Per-course evidence for selected open electives outside the PDF directories."""

import hashlib
import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from .catalog import DATA, YEARS, Source, course_id
from .records import CourseCode, Model, RepeatEvidence

PAGES = DATA / "sources" / "course_hours"
FIELD_EXPERIENCE = (
    "Document an approved experience with 150 field hours for each three-credit award"
)


class PageEntry(Model):
    title: str = Field(min_length=1, max_length=240)
    hours: list[StrictInt] = Field(min_length=1, max_length=19)
    source: Source
    business_only: StrictBool = False
    non_stem: StrictBool = False
    repeat_condition: str | None = Field(default=None, min_length=1, max_length=200)

    def repeat(self, code: str) -> RepeatEvidence | None:
        if not self.repeat_condition:
            return None
        return RepeatEvidence(
            hours=[h for h in self.hours if h > 0],
            source_id=self.source.source_id,
            locator=f"{code} / Repeat credit",
            condition=self.repeat_condition,
        )


def page_digest(entries: dict[str, PageEntry]) -> str:
    facts = {code: entry.model_dump(mode="json") for code, entry in entries.items()}
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


class PageDirectory(Model):
    edition: str
    entries: dict[CourseCode, PageEntry] = Field(min_length=1)
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def reviewed_sources(self) -> Self:
        if self.edition not in YEARS or self.digest != page_digest(self.entries):
            raise ValueError("Unrecognized or changed course page collection")
        seen = set()
        for code, entry in self.entries.items():
            source = entry.source
            identity = course_id(source.url, self.edition, code)
            if (
                identity in seen
                or source.edition != self.edition
                or source.source_id != f"course.{code.replace(' ', '')}.{self.edition}"
                or source.format != "rendered text"
                or source.review_state != "checked"
                or not source.content_hash
                or not source.retrieved_at
                or datetime.fromisoformat(source.retrieved_at).tzinfo is None
                or source.effective_from != "Fall " + self.edition[:4]
                or source.effective_until != "Summer " + self.edition[5:]
                or not source.locator.startswith(code + " /")
                or entry.hours != sorted(set(entry.hours))
                or min(entry.hours) < 0
                or max(entry.hours) > 18
                or (
                    entry.repeat_condition
                    and 0 in entry.hours
                    and (
                        code != "IS 3397"
                        or entry.hours != [0, 3]
                        or entry.repeat_condition != FIELD_EXPERIENCE
                    )
                )
            ):
                raise ValueError(f"Check the source and credit values for {code} in {self.edition}")
            seen.add(identity)
        return self


def load_pages(year: str, folder: Path = PAGES) -> PageDirectory:
    if year not in YEARS:
        raise ValueError("Unknown course edition")
    book = PageDirectory.model_validate_json((folder / (year + ".pages.json")).read_bytes())
    if book.edition != year:
        raise ValueError("Unexpected edition in the course pages")
    return book


@lru_cache(maxsize=len(YEARS))
def course_pages(year: str) -> PageDirectory | None:
    try:
        return load_pages(year)
    except (OSError, ValueError):
        return None
