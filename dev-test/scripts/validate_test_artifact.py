#!/usr/bin/env python3
"""Validate DEV-SUITE test-case and automation-spec JSON artifacts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SUPPORTED_PROTOCOLS = {"DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"}
COMMON = {
    "protocol_version", "id", "type", "change", "version", "status", "owner",
    "sources", "applies_to", "risks", "evidence", "updated_at",
}
TEST_STATUSES = {"Draft", "Ready", "NeedsReview", "Deprecated", "Superseded"}
RULES = {
    "test-scenario": {
        "prefix": "TSC-",
        "required": {
            "name", "traceability", "risk_refs", "preconditions", "triggers", "participants",
            "input_classes", "expected_outcomes", "oracle_refs", "state_and_data_effects",
            "target_layers", "priority", "test_case_refs",
        },
        "ready_required": {"traceability", "expected_outcomes", "oracle_refs", "target_layers"},
    },
    "test-case": {
        "prefix": "TC-",
        "required": {
            "name", "traceability", "priority", "preconditions", "data_refs", "steps",
            "expected_results", "oracle_refs", "cleanup", "execution_method", "automation_refs",
        },
        "ready_required": {"traceability", "steps", "expected_results", "oracle_refs"},
    },
    "test-data-partition": {
        "prefix": "TDP-",
        "required": {
            "name", "traceability", "dimension", "classes", "boundaries", "constraints",
            "sensitivity", "generation", "cleanup", "test_case_refs",
        },
        "ready_required": {"traceability", "dimension", "classes", "test_case_refs"},
    },
    "test-data-set": {
        "prefix": "TD-",
        "required": {
            "name", "partition_refs", "data_definition", "generation", "constraints",
            "sensitivity", "isolation", "cleanup", "test_case_refs",
        },
        "ready_required": {"data_definition", "generation", "cleanup", "test_case_refs"},
    },
    "test-environment": {
        "prefix": "TENV-",
        "required": {
            "name", "topology", "component_versions", "contract_versions", "configuration_refs",
            "dependency_refs", "data_refs", "isolation", "reset", "limitations",
        },
        "ready_required": {"topology", "component_versions", "isolation", "reset"},
    },
    "test-condition": {
        "prefix": "TCOND-",
        "required": {
            "name", "condition_type", "setup", "trigger", "observation", "reset",
            "dependency_refs", "test_case_refs",
        },
        "ready_required": {"condition_type", "setup", "observation", "reset", "test_case_refs"},
    },
    "automation-spec": {
        "prefix": "AUT-",
        "required": {
            "test_case_refs", "target_layer", "data_setup", "dependencies", "assertions",
            "entrypoint", "triggers", "isolation", "stability",
        },
        "ready_required": {
            "test_case_refs", "target_layer", "data_setup", "assertions", "entrypoint",
            "triggers", "isolation", "stability",
        },
    },
}


def _timestamp(value: Any) -> bool:
    return isinstance(value, str) and bool(
        re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value)
    )


EXPECTED_FIELDS = {"expected_results", "expected_outcomes", "assertions"}
SCALAR_FIELDS = EXPECTED_FIELDS | {"classes", "data_definition", "stability", "observation"}


def _has_content(value: Any, field: str) -> bool:
    """Require each listed item to contain evidence, allowing optional object fields."""
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return bool(value) and all(_has_content(item, field) for item in value)
    if isinstance(value, dict):
        # An explicitly named result is a literal JSON value, even when null or empty.
        if field in EXPECTED_FIELDS and value.keys() & {"value", "expected", "outcome"}:
            return True
        return any(_has_content(item, field) for key, item in value.items()
                   if key not in {"note", "notes", "comment", "comments"})
    return field in SCALAR_FIELDS and isinstance(value, (bool, int, float))


def validate_artifact(document: Any) -> list[str]:
    if not isinstance(document, dict):
        return ["artifact must be a JSON object"]

    artifact_type = document.get("type")
    rule = RULES.get(artifact_type) if isinstance(artifact_type, str) else None
    if rule is None:
        return [f"unsupported artifact type: {artifact_type!r}"]

    errors: list[str] = []
    missing = sorted((COMMON | rule["required"]) - document.keys())
    if missing:
        errors.append(f"missing fields: {', '.join(missing)}")
    protocol = document.get("protocol_version")
    if not isinstance(protocol, str) or protocol not in SUPPORTED_PROTOCOLS:
        errors.append("unsupported protocol_version")
    if not isinstance(document.get("id"), str) or not document["id"].startswith(rule["prefix"]):
        errors.append(f"id must start with {rule['prefix']}")
    status = document.get("status")
    if not isinstance(status, str) or status not in TEST_STATUSES:
        errors.append(f"invalid status for {artifact_type}")
    for field in ("change", "owner"):
        if not isinstance(document.get(field), str) or not document[field].strip():
            errors.append(f"{field} must be a non-empty string")
    if not isinstance(document.get("version"), (str, int)) or isinstance(document.get("version"), bool):
        errors.append("version must be a string or integer")
    if not _timestamp(document.get("updated_at")):
        errors.append("updated_at must be an ISO-8601 timestamp with timezone")

    if status == "Ready":
        for field in sorted(rule["ready_required"]):
            value = document.get(field)
            if not isinstance(value, (str, list, dict)) or not _has_content(value, field):
                errors.append(f"Ready {artifact_type} requires {field}")
        if artifact_type == "test-case":
            if not isinstance(document.get("name"), str) or not document["name"].strip():
                errors.append("Ready test-case requires a non-empty name")
            for field in ("preconditions", "data_refs", "cleanup", "automation_refs"):
                if field == "automation_refs" and document.get("execution_method") == "Automated":
                    continue
                value = document.get(field)
                if value != [] and not _has_content(value, field):
                    errors.append(f"Ready test-case requires {field} content or [] when not applicable")

    if artifact_type in ("test-case", "test-scenario") and document.get("priority") not in (
        "Critical", "High", "Medium", "Low"
    ):
        errors.append(f"{artifact_type} priority must be Critical/High/Medium/Low")
    if artifact_type == "test-case":
        if document.get("execution_method") not in ("Manual", "AutomationCandidate", "Automated"):
            errors.append("test-case execution_method must be Manual/AutomationCandidate/Automated")
        if document.get("execution_method") == "Automated" and not _has_content(
            document.get("automation_refs"), "automation_refs"
        ):
            errors.append("Automated test-case requires automation_refs")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    args = parser.parse_args()
    try:
        document = json.loads(args.artifact.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: unable to read artifact: {exc}", file=sys.stderr)
        return 2
    errors = validate_artifact(document)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("Test artifact is structurally valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
