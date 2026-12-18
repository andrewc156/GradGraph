"""Local KSU forecasts and dated public section imports."""

import csv
import io
import json
import re
from functools import cache
from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from .catalog import DATA
from .forecast import ForecastIndex, Rows, compile_forecast
from .records import LEARNING_SUPPORT, Model, normalize_course, normalize_term
from .schedule import Availability, Coverage, Section, SectionSnapshot

FORECAST_NOTICE = (
    "The local forecast is missing or does not match the reviewed snapshot. "
    "Check the published schedule or restore the forecast files."
)


@cache
def _forecast() -> tuple[ForecastIndex | None, Rows]:
    try:
        expected, rows = compile_forecast(DATA)
        stored = ForecastIndex.model_validate_json((DATA / "offerings/forecast.json").read_bytes())
    except (OSError, ValueError, csv.Error):
        return None, {}
    if stored != expected:
        return None, {}
    return expected, rows


def version() -> str:
    index, _ = _forecast()
    return index.version if index else "unavailable"


def forecast_terms(course: str) -> set[str]:
    """Positive cells without student assumptions or section overrides."""
    index, rows = _forecast()
    return {
        term
        for term, value in rows.get(course, {}).items()
        if index and value and all(part in index.formats for part in value.split("/"))
    }


def forecast_courses() -> set[str]:
    """Retain only the forecast courses in the planner's undergraduate code range."""
    return {
        course
        for course in _forecast()[1]
        if course in LEARNING_SUPPORT or 1000 <= int(course.split()[1][:4]) < 5000
    }


def availability(course: str, term: str, snapshot: SectionSnapshot | None = None) -> Availability:
    course = normalize_course(course)
    term = normalize_term(term)
    subject = course.split()[0]
    if snapshot is not None:
        sections = [s for s in snapshot.sections if s.course == course and s.term == term]
        complete = snapshot.complete_for(course, term)
        if sections or complete is not None:
            formats = list(dict.fromkeys(s.delivery for s in sections if s.status != "canceled"))
            if formats:
                state = "scheduled"
                detail = "Listed section. Check seats, permissions and meeting times."
            elif complete:
                state = "not_expected"
                detail = "Complete schedule has no non-canceled section."
            else:
                state = "unknown"
                detail = "Partial schedule cannot rule out another section."
            return Availability(
                state=state,
                formats=formats,
                complete=bool(complete),
                source=snapshot.source,
                snapshot_date=snapshot.snapshot_date,
                detail=("Synthetic schedule. " if snapshot.synthetic else "") + detail,
            )

    index, rows = _forecast()
    if index is None:
        return Availability(
            state="unknown",
            formats=[],
            complete=False,
            source="KSU course forecast",
            snapshot_date=None,
            detail=FORECAST_NOTICE,
        )
    complete = term in index.complete.get(subject, [])
    code = rows.get(course, {}).get(term, "")
    formats = []
    if code and all(part in index.formats for part in code.split("/")):
        formats = [index.formats[part] for part in code.split("/")]
        state = "forecast"
        detail = f"KSU forecasts {code}. Sections and times can change."
    elif complete:
        state = "not_expected"
        detail = (
            "KSU marks a dash for this term."
            if code == "-"
            else "No row in the complete KSU forecast."
        )
    else:
        state = "unknown"
        detail = "The forecast lacks complete coverage for this subject and term."
    if term in index.construction:
        detail += " KSU is still updating this term."
    return Availability(
        state=state,
        formats=formats,
        complete=complete,
        source="KSU course forecast",
        snapshot_date=index.snapshot_date,
        detail=detail,
    )


MAX_BYTES = 1_000_000


class ImportRequest(Model):
    model_config = ConfigDict(str_strip_whitespace=False)
    format: Literal["csv", "json"]
    content: str = Field(min_length=1, max_length=MAX_BYTES, strict=True)

    @field_validator("content")
    @classmethod
    def check_size(cls, value: str) -> str:
        if len(value.encode()) > MAX_BYTES:
            raise ValueError("Section file exceeds 1 MB")
        return value


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field")
    return obj


def _csv_snapshot(content: str) -> dict:
    reader = csv.reader(io.StringIO(content, newline=""), strict=True)
    headers = next(reader, [])
    metadata = {"source", "snapshot_date", "synthetic"}
    allowed = metadata | {"kind"} | Section.model_fields.keys() | Coverage.model_fields.keys()
    if not headers or len(set(headers)) != len(headers) or not set(headers) <= allowed:
        raise ValueError("Invalid section headers")
    result = {"sections": [], "coverage": []}
    structured = {"synthetic", "credits", "permission", "arranged", "meetings", "links", "complete"}
    for count, values in enumerate(reader, start=1):
        if count > 3000:
            raise ValueError("Too many section and coverage rows")
        row = {key: value for key, value in zip(headers, values, strict=True) if value}
        for key in structured.intersection(row):
            row[key] = json.loads(row[key], object_pairs_hook=_unique_object)
        for key in metadata.intersection(row):
            value = row.pop(key)
            if key in result and (type(result[key]) is not type(value) or result[key] != value):
                raise ValueError("Inconsistent snapshot metadata")
            result[key] = value
        kind = row.pop("kind", "section")
        if kind not in {"section", "coverage"}:
            raise ValueError("Invalid row type")
        result["coverage" if kind == "coverage" else "sections"].append(row)
    return result


def import_sections(request: ImportRequest) -> SectionSnapshot:
    """Reject malformed files as a unit. Never echo uploaded content to API callers."""
    try:
        content = request.content.removeprefix("\ufeff")
        if request.format == "csv":
            data = _csv_snapshot(content)
        else:
            data = json.loads(content, object_pairs_hook=_unique_object)
        snapshot = SectionSnapshot.model_validate_json(json.dumps(data), strict=True)
        if not snapshot.sections and not snapshot.coverage:
            raise ValueError("Empty snapshot")
        labels = [snapshot.source]
        for row, section in zip(data.get("sections", []), snapshot.sections, strict=True):
            if len(row.get("links", {})) != len(section.links):
                raise ValueError("Duplicate course in section links")
            labels.extend([section.part_of_term, section.topic, section.crn])
            for crns in section.links.values():
                labels.extend(crns)
        if any(re.search(r"^[=+@-]|[<>\x00-\x1f\x7f]", label) for label in labels):
            raise ValueError("Unsafe text in snapshot")
        return snapshot
    except (ValueError, csv.Error, RecursionError):
        raise ValueError(
            "Invalid section file. Check source, snapshot date, coverage, section fields and meetings."
        ) from None
