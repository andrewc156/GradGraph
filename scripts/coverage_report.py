"""Rebuild the evidence and change report from the immutable public snapshots."""

import argparse
from itertools import pairwise

from packages.planner.catalog import ROOT, YEARS, catalog, policy_sources
from packages.planner.history import difference
from packages.planner.library import library

DEST = ROOT / "docs" / "catalogs.md"


def report() -> str:
    items = library()
    keys = [
        "core",
        "field",
        "major",
        "electives",
        "grades",
        "prerequisites",
        "equivalents",
        "graduation",
        "offerings",
    ]
    lines = [
        "# BSCS catalog coverage",
        "",
        (
            "The degree and general education entries were checked separately in all eleven editions. "
            "The archived KSU undergraduate PDFs supply the program and core for 2017–18 through 2024–25. "
            "For the other three years the sources are the rendered program and core entries. "
            "Each revision has a content digest and source ledger in its [source file](../data/sources/editions). "
            "A catalog on record stays visible even if attendance appears inconsistent."
        ),
        "",
        (
            "Checked means the published block was transcribed and tested with the cases below. Partial means a decision can still require confirmation. "
            "Current projection means the university's 2026–27 graduation rules apply for planning. "
            "Review [the policy ledger](../data/sources/policy.json) for dates and scopes. "
            "The [original index](../GradGraph_KSU_Catalogs.json) supplies discovery links and cross-checks."
        ),
        "",
        "| Edition | Paths | " + " | ".join(k.title() for k in keys) + " |",
        "|---|---:|" + "---|" * len(keys),
    ]
    for item in items:
        lines.append(
            f"| [{item.year}]({item.url}) | {len(item.pathways)} | "
            + " | ".join(item.coverage.get(k, "missing") for k in keys)
            + " |"
        )
    lines.extend(
        [
            "",
            "## Tests and interpretation",
            "",
            (
                "The [32 passing ledgers](../fixtures/transcripts.py) are specified independently of the catalog compiler. "
                "They demonstrate allocation, without claiming the historical sections ran. "
                "[Edition tests](../tests/test_editions.py) require 120 hours with no unused credit in every pathway. "
                "Each year also faces an unrelated replacement for CS 4850 and a grade immediately below its published threshold."
            ),
            "",
            "| Check | Example | Evidence |",
            "|---|---|---|",
            "| Prerequisites versus admission | The 2018–19 admission threshold covers the second pair. The 2025–26 progression condition covers all four. | [Edition boundaries](../tests/test_editions.py) |",
            "| Math, science, field and carryovers | Reject missing labs, missing surplus and invented credit. | [Allocation](../tests/test_audit.py), [tampering](../tests/test_audit_extra.py) |",
            "| Major, additional and electives | No credit reuse. Check the CS quota, the upper math choice, retired labs and all three concentrations. | [Year-specific ledgers](../tests/test_editions.py) |",
            "| Equivalence | A shared number cannot authorize a prefix substitution. Scope and date limit each decision. | [Approval cases](../tests/test_audit.py) |",
            "| Catalog status | A qualifying summer counts. A missed academic year, major change or readmission limits the window. | [Eligibility](../tests/test_history.py), [comparison](../tests/test_compare.py) |",
            "| Graduation | Verify residence, level, institutional and cumulative GPAs, and the four legislative requirements. | [Checks](../tests/test_graduation.py), [GPA](../tests/test_gpa.py) |",
            "",
            "## Dated university policies",
            "",
        ]
    )
    for source in policy_sources():
        lines.append(
            f"- [{source.locator}]({source.url}) · {source.retrieved_at[:10]}. {source.finding}"
        )
    for item in items:
        lines.extend(["", f"## {item.year}", ""])
        if not item.available:
            lines.append(f"[Source]({item.url}). Reviewed rules unavailable.")
            continue
        e = catalog(item.year)
        lines.append(
            f"Revision [{e.version}](../data/sources/editions/{e.year}.json). "
            + f"Options include {', '.join(item.pathways.values())}."
        )
        lines.append("")
        for s in e.sources:
            lines.append(
                f"- [{s.locator}]({s.url}) · {s.retrieved_at[:10] if s.retrieved_at else 'no capture'} · {s.review_state}. {s.finding}"
            )
        lines.append("")
        lines.extend(
            "- " + note
            for note in dict.fromkeys(e.notes + e.recommendations)
            if note not in (s.finding for s in e.sources)
        )
    lines.extend(
        [
            "",
            "## Adjacent changes",
            "",
            "For lists, the two sides are removed and added choices. See Compare in the app for every individual sequence and course title. Every inferred prefix lead needs verification.",
            "",
        ]
    )
    for year, next_year in pairwise(YEARS):
        lines.extend([f"### {year} → {next_year}", ""])
        for c in difference(catalog(year), catalog(next_year)).changes:
            if c.kind == "sequence":
                before, after = (
                    str(len(v.split(", "))) + " combinations" if v else "0 combinations"
                    for v in [c.before, c.after]
                )
            elif c.kind == "course" and (c.before is None or c.after is None):
                continue
            else:
                before, after = c.before or "—", c.after or "—"
            subject = " · ".join(x for x in [c.subject, c.branch, c.kind] if x)
            lines.append(f"- **{subject}**. {before} → {after}")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = report()
    if args.check:
        if not DEST.is_file() or DEST.read_text() != output:
            raise SystemExit("Catalog report is stale. Run the rebuild command after review.")
    else:
        DEST.write_text(output)
