import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from .audit import AuditRequest, audit
from .comparison import CatalogComparison, compare_catalogs
from .gpa import GpaRequest, compute_gpa
from .library import library
from .sample import SampleRequest, solve_sample


def run(command: str, data: dict):
    if command == "catalogs":
        return [edition.model_dump(mode="json") for edition in library()]
    if command == "audit":
        return audit(AuditRequest.model_validate(data)).model_dump(mode="json")
    if command == "compare":
        return compare_catalogs(CatalogComparison.model_validate(data)).model_dump(mode="json")
    if command == "gpa":
        return compute_gpa(GpaRequest.model_validate(data)).model_dump(mode="json")
    if data.get("kind") == "sample":
        data = {k: v for k, v in data.items() if k != "kind"}
    return solve_sample(SampleRequest.model_validate(data)).model_dump(mode="json")


def main():
    parser = argparse.ArgumentParser(prog="gradgraph")
    parser.add_argument("command", choices=["sample", "catalogs", "audit", "gpa", "compare"])
    parser.add_argument("input", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        payload = json.loads(args.input.read_text()) if args.input else {}
        if not isinstance(payload, dict):
            raise TypeError("Provide a request object")
        print(json.dumps(run(args.command, payload), indent=2))
    except ValidationError as error:
        print(error.json(include_input=False, include_context=False), file=sys.stderr)
        raise SystemExit(2)
    except (OSError, ValueError, TypeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
