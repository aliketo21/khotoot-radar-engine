#!/usr/bin/env python3
"""Validate RADAR source-registry YAML files against the JSON schema.

Usage: python3 tools/validate_registry.py <registry_dir> [schema_path]
Needs: pyyaml, jsonschema (both free, open source).
"""
import json
import pathlib
import sys

import yaml
from jsonschema import Draft202012Validator, FormatChecker


def main() -> int:
    reg = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "registry/sources")
    schema_path = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else pathlib.Path(__file__).parent.parent / "schemas/source-registry.schema.json")
    validator = Draft202012Validator(json.loads(schema_path.read_text()), format_checker=FormatChecker())
    files = sorted(p for p in reg.rglob("*.yaml"))
    bad = 0
    ids = set()
    for f in files:
        data = yaml.safe_load(f.read_text())
        errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
        if isinstance(data, dict) and data.get("id") in ids:
            errors.append(f"duplicate id {data['id']}")
        if isinstance(data, dict):
            ids.add(data.get("id"))
        if errors:
            bad += 1
            for e in errors:
                print(f"FAIL {f}: {getattr(e, 'message', e)}")
        else:
            print(f"ok   {f}")
    print(f"{len(files) - bad}/{len(files)} valid")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
