"""Offline catalog inventory. Never substitute an edition that happens to be present."""

import json

from .catalog import DATA, PATHS, ROOT, Edition, Source, catalog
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
    index = json.loads((ROOT / "GradGraph_KSU_Catalogs.json").read_text())
    summaries = []
    for entry in index["catalogs"]:
        year = entry["academic_year"]
        url = entry["bs_cs_url"]
        if (DATA / "catalogs" / year / "degree.json").exists():
            summaries.append(summarize(catalog(year), url))
        else:
            summaries.append(
                CatalogSummary(
                    year=year,
                    url=url,
                    version=None,
                    available=False,
                    framework=entry["expected_general_education_framework"],
                    pathways={},
                    coverage={},
                    notes=["This edition has no reviewed rule file. Check the original catalog."],
                    sources=[],
                )
            )
    return summaries
