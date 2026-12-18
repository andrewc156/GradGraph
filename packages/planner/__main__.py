import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from .alternatives import ScenarioComparison, compare_plans
from .archive import PlanFile, restore
from .audit import AuditRequest, audit
from .comparison import CatalogComparison, compare_catalogs
from .explain import ExplainRequest, explain
from .gpa import GpaRequest, compute_gpa
from .import_limits import PLAN_FILE_BYTES, REQUEST_BYTES, read_request
from .library import library
from .offerings import ImportRequest, import_sections
from .sample import SampleRequest, solve_sample
from .scenario import PlanRequest
from .solve import solve_plan


def run(command: str, data: dict):
    if command == "catalogs":
        return [edition.model_dump(mode="json") for edition in library()]
    if command == "restore":
        return restore(PlanFile.model_validate(data)).model_dump(mode="json")
    if command == "audit":
        return audit(AuditRequest.model_validate(data)).model_dump(mode="json")
    if command == "explain":
        return explain(ExplainRequest.model_validate(data)).model_dump(mode="json")
    if command == "compare" and data.get("kind") == "scenarios":
        return compare_plans(ScenarioComparison.model_validate(data)).model_dump(mode="json")
    if command == "compare":
        return compare_catalogs(CatalogComparison.model_validate(data)).model_dump(mode="json")
    if command == "gpa":
        return compute_gpa(GpaRequest.model_validate(data)).model_dump(mode="json")
    if command == "plans" and data.get("kind") != "sample":
        return solve_plan(PlanRequest.model_validate(data)).model_dump(mode="json")
    if command == "sections":
        return import_sections(ImportRequest.model_validate(data)).model_dump(mode="json")
    if data.get("kind") == "sample":
        data = {k: v for k, v in data.items() if k != "kind"}
    return solve_sample(SampleRequest.model_validate(data)).model_dump(mode="json")


def main():
    parser = argparse.ArgumentParser(prog="gradgraph")
    parser.add_argument(
        "command",
        choices=[
            "sample",
            "plans",
            "sections",
            "catalogs",
            "audit",
            "gpa",
            "compare",
            "explain",
            "restore",
        ],
    )
    parser.add_argument("input", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        limit = PLAN_FILE_BYTES if args.command == "restore" else REQUEST_BYTES
        payload = read_request(args.input, limit) if args.input else {}
        print(json.dumps(run(args.command, payload), indent=2))
    except ValidationError as error:
        messages = [issue["msg"] for issue in error.errors()[:20]]
        print(json.dumps(messages), file=sys.stderr)
        raise SystemExit(2)
    except (OSError, ValueError, TypeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
