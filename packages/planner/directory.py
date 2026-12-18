"""Published hours for courses beyond the BSCS lists. These facts never grant enrollment."""

import csv
import hashlib
import io
from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from .catalog import DATA, YEARS, Source
from .records import CourseCode, Model, normalize_course

DIRECTORY = DATA / "sources/course_hours"


class CreditEntry(Model):
    title: str = Field(min_length=1, max_length=146)
    hours: list[int] = Field(min_length=1, max_length=19)
    page: int = Field(ge=1)

    @model_validator(mode="after")
    def values(self) -> Self:
        if self.hours != sorted(set(self.hours)) or min(self.hours) < 0 or max(self.hours) > 18:
            raise ValueError("Check the published course hours")
        return self


class CreditManifest(Model):
    source: Source
    first: int = Field(ge=1)
    last: int = Field(ge=1)
    content_hash: str = Field(pattern="^[0-9a-f]{64}$")
    count: int = Field(ge=1)
    unresolved: list[CourseCode]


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
        ):
            raise ValueError("Inconsistent course directory")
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
