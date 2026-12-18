"""A future degree import must leave the active registration policy unchanged."""

import json
import shutil
import subprocess
import sys

import pytest

from packages.planner.catalog import CURRENT, ROOT, YEARS, catalog

NEXT = "2027-2028"


def synthetic_entry():
    return {
        "academic_year": NEXT,
        "catoid": 900,
        "poid": 901,
        "bs_cs_url": "https://catalog.kennesaw.edu/preview_program.php?catoid=900&poid=901",
        "general_education_url": "https://catalog.kennesaw.edu/content.php?catoid=900&navoid=902",
        "academic_policies_index_url": "https://catalog.kennesaw.edu/content.php?catoid=900&navoid=903",
        "pdf_fallback": None,
        "expected_general_education_framework": "core_impacts",
        "expected_program_hours": 120,
        "expected_bucket_hours": {
            "general_education": 42,
            "field": 18,
            "major": 40,
            "major_electives_or_concentration": 15,
            "free": 5,
        },
        "review_checkpoint": "Synthetic importer test only",
    }


def test_later_degree_is_discovered_without_enabling_new_policy_or_replacing_an_edition(tmp_path):
    # Import a test-only catalog in a separate process, with no in-memory cache.
    for folder in ["packages", "scripts", "data", "fixtures"]:
        shutil.copytree(
            ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__")
        )
    shutil.copy(ROOT / "GradGraph_KSU_Catalogs.json", tmp_path)
    extra = tmp_path / "data/sources/inventory"
    extra.mkdir(exist_ok=True)
    row = synthetic_entry()
    (extra / f"{NEXT}.json").write_text(json.dumps(row))

    def invoke(*command):
        return subprocess.run(
            [sys.executable, *command], cwd=tmp_path, check=True, stdout=subprocess.PIPE, text=True
        ).stdout

    missing = json.loads(invoke("-m", "packages.planner", "catalogs"))
    assert [e["year"] for e in missing] == [*YEARS, NEXT]
    assert not missing[-1]["available"] and missing[-1]["url"] == row["bs_cs_url"]
    file = tmp_path / "data/sources/editions" / f"{NEXT}.json"
    base = json.loads((file.parent / f"{CURRENT}.json").read_text())
    base.pop("course_details", None)
    base.update(
        year=NEXT,
        notes=["Synthetic"],
        recommendations=[],
        review_leads=[],
        core_guidance={},
        cautions={},
    )
    base["sources"] = [
        {
            **s,
            "source_id": f"{key}.{NEXT}",
            "edition": NEXT,
            "url": row[url],
            "effective_from": "Fall 2027",
            "effective_until": "Summer 2028",
            "review_state": "partial",
            "finding": "Test only",
        }
        for key, url, s in [
            ("degree", "bs_cs_url", base["sources"][0]),
            ("core", "general_education_url", base["sources"][1]),
        ]
    ]
    file.write_text(json.dumps(base))
    invoke("-m", "scripts.import_catalog", str(file), "--year", NEXT)
    invoke("-m", "scripts.catalogs", "--year", NEXT)
    invoke("-m", "scripts.catalogs", "--year", NEXT, "--check")
    assert "no additional course pages" in invoke("-m", "scripts.course_directory", "--year", NEXT)
    inventory = json.loads(invoke("-m", "packages.planner", "catalogs"))
    assert inventory[-1]["available"] and inventory[-1]["version"] != catalog(CURRENT).version
    assert inventory[:-1] == missing[:-1]
    built = json.loads((tmp_path / "data/catalogs" / NEXT / "degree.json").read_text())
    assert not any(rule.get("guidance") for rule in built["rules"])
    current = invoke(
        "-c",
        "from packages.planner.enrollment import rulebook; from packages.planner.audit_types import AuditRequest; print(rulebook().edition,AuditRequest().year)",
    )
    assert current.strip() == f"{CURRENT} {CURRENT}"


@pytest.mark.parametrize(
    "issue",
    [
        "duplicate",
        "broken_period",
        "wrong_program",
        "other_catalog",
        "wrong_hours",
        "missing_bucket",
    ],
)
def test_extra_inventory_rows_cannot_overwrite_or_redirect_existing_sources(tmp_path, issue):
    from packages.planner.catalog import read_inventory

    row = synthetic_entry()
    if issue == "duplicate":
        row["academic_year"] = CURRENT
    if issue == "broken_period":
        row["academic_year"] = "2027-2031"
    if issue == "wrong_program":
        row["poid"] = 903
    if issue == "other_catalog":
        row["general_education_url"] = row["general_education_url"].replace("=900", "=84")
    if issue == "wrong_hours":
        row["expected_program_hours"] = 123
    if issue == "missing_bucket":
        row["expected_bucket_hours"].pop("free")
    (tmp_path / (row["academic_year"] + ".json")).write_text(json.dumps(row))
    with pytest.raises(ValueError):
        read_inventory(tmp_path)
