import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from .sample import SampleRequest, solve_sample


def main():
    parser = argparse.ArgumentParser(prog="gradgraph")
    parser.add_argument("command", choices=["sample"])
    parser.add_argument("input", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        payload = json.loads(args.input.read_text()) if args.input else {}
        if payload.get("kind") == "sample":
            payload.pop("kind")
        result = solve_sample(SampleRequest.model_validate(payload))
        print(result.model_dump_json(indent=2))
    except (OSError, ValueError, ValidationError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
