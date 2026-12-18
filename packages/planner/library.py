"""Offline catalog inventory. Never substitute an edition that happens to be present."""

from .catalog import EDITIONS, PATHS, Edition, Source, UnavailableCatalog, catalog
from .records import Model


class CatalogSummary(Model):
    year: str
    available: bool
    url: str
    version: str | None
    framework: str
    pathways: dict[str, str]
    coverage: dict[str, str]
    notes: list[str]
    sources: list[Source]


def summarize(edition: Edition, url: str) -> CatalogSummary:
    return CatalogSummary(
        year=edition.year,
        available=True,
        url=url,
        version=edition.version,
        framework=edition.framework,
        pathways={k: PATHS[k] for k in edition.pathways},
        coverage=edition.coverage,
        notes=edition.notes,
        sources=edition.sources,
    )


def library() -> list[CatalogSummary]:
    summaries = []
    for year, entry in EDITIONS.items():
        url = entry["bs_cs_url"]
        try:
            summaries.append(summarize(catalog(year), url))
        except UnavailableCatalog as issue:
            summaries.append(
                CatalogSummary(
                    year=year,
                    url=url,
                    version=None,
                    available=False,
                    framework=entry["expected_general_education_framework"],
                    pathways={},
                    coverage={},
                    notes=[str(issue)],
                    sources=[],
                )
            )
    return summaries
