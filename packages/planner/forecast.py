"""Reconstruct the KSU forecast index from reviewed local facts."""

import csv
import hashlib
import io
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from .records import Model, Term, normalize_term, term_number
from .schedule import Delivery

LEGEND = {
    "F": "in_person",
    "H": "hybrid",
    "O(S)": "synchronous",
    "O(A)": "asynchronous",
    "O": "online",
    "*": "unknown",
    "-": "not_expected",
    "FA": "Fall",
    "SP": "Spring",
    "SU": "Summer",
}
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
type Rows = dict[str, dict[str, str]]


class ForecastSource(Model):
    url: str = Field(pattern=r"^https://campus\.kennesaw\.edu/")
    retrieved_at: AwareDatetime
    content_hash: Digest
    facts_hash: Digest
    snapshot_date: date
    legend: dict[str, str]
    absent_in_complete_forecast: Literal["not_expected"]
    construction: list[Term]
    header_corrections: dict[str, dict[str, Term]]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.legend != LEGEND or self.retrieved_at.date() != self.snapshot_date:
            raise ValueError("Review the KSU forecast legend and capture date")
        return self


class ForecastIndex(Model):
    version: Digest
    snapshot_date: date
    formats: dict[str, Delivery]
    construction: list[Term]
    complete: dict[str, list[Term]]
    flags: dict[str, int]


def compile_forecast(data: Path) -> tuple[ForecastIndex, Rows]:
    metadata = (data / "sources/forecast.json").read_bytes()
    source = ForecastSource.model_validate_json(metadata)
    raw = (data / "offerings" / f"{source.snapshot_date}.csv").read_bytes()
    if hashlib.sha256(raw).hexdigest() != source.facts_hash:
        raise ValueError("Forecast CSV differs from reviewed facts")

    reader = csv.reader(io.StringIO(raw.decode()), strict=True)
    header = next(reader, [])
    terms = header[1:]
    if (
        not terms
        or header[0] != "course"
        or len(set(terms)) != len(terms)
        or any(normalize_term(t) != t for t in terms)
    ):
        raise ValueError("Expected unique forecast term columns")
    formats = {key: source.legend[key] for key in ("F", "H", "O(S)", "O(A)", "O", "*")}
    complete = {}
    flags = Counter()
    rows = {}
    for record in reader:
        if (
            not record
            or not re.fullmatch(r"[A-Z]{2,6} \d{4}[A-Z]?", record[0])
            or record[0] in rows
        ):
            raise ValueError("Expected one row per forecast course")
        course, *values = record
        rows[course] = dict(zip(terms, values, strict=True))
        subject = course.split()[0]
        if subject not in complete:
            complete[subject] = (
                set(terms)
                - set(source.construction)
                - set(source.header_corrections.get(subject, {}).values())
            )
        for term, value in rows[course].items():
            if value != "-" and not all(code in formats for code in value.split("/")):
                complete[subject].discard(term)
                if value:
                    flags[value] += 1
    if not rows:
        raise ValueError("No undergraduate forecast rows")
    index = ForecastIndex(
        version=hashlib.sha256(metadata + raw).hexdigest(),
        snapshot_date=source.snapshot_date,
        formats=formats,
        construction=source.construction,
        complete={
            subject: sorted(available, key=term_number) for subject, available in complete.items()
        },
        flags=flags,
    )
    return index, rows
