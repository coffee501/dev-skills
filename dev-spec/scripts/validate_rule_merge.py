#!/usr/bin/env python3
"""Validate that a merged rule increment, archive and impact notice agree."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any


VERSIONED_REF = re.compile(
    r"^[A-Za-z][A-Za-z0-9]*-(?:PENDING-)?[A-Za-z0-9][A-Za-z0-9._-]*@(?:v[0-9]+|sha256:[A-Fa-f0-9]+)$"
)
EMPTY_BOUNDARY_TERMS = ("none", "no known", "not found", "无已知", "未发现", "未检索到", "空")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tuple(value: Any) -> tuple:
    if isinstance(value, dict):
        return tuple((key, _tuple(item)) for key, item in sorted(value.items()))
    if isinstance(value, list):
        return tuple(_tuple(item) for item in value)
    return (value,)


def _version_ref(version: Any) -> str:
    return f"v{version}" if isinstance(version, int) and not isinstance(version, bool) else str(version)


def _increment_ref(increment: dict[str, Any]) -> str:
    return f"{increment.get('id')}@{_version_ref(increment.get('version'))}"


def _archive_errors(archive: Any, *, baseline: bool = False) -> list[str]:
    if not isinstance(archive, dict):
        return ["archive must be a JSON object"]
    errors: list[str] = []
    required = {
        "protocol_version", "id", "type", "change", "archive_identity", "rule_increment",
        "base", "entry_scope", "confirmation_refs",
        "evidence_refs", "result_locations", "diff_summary", "guard_results", "updated_at",
    }
    required.update({"baseline"} if baseline else {"candidate", "gate_ref"})
    missing = sorted(required - archive.keys())
    if missing:
        errors.append("rule archive missing fields: " + ", ".join(missing))
    if archive.get("type") != "rule-archive":
        errors.append("archive type must be rule-archive")
    if archive.get("fact_kind", "specification") != "specification":
        errors.append("archive.fact_kind must be specification when supplied")
    if archive.get("protocol_version") not in {"DEV-SUITE-8.0", "DEV-SUITE-8.1"}:
        errors.append("unsupported rule archive protocol_version")
    for field in ("change", "diff_summary", "updated_at"):
        if not isinstance(archive.get(field), str) or not archive[field].strip():
            errors.append(f"archive {field} must be a non-empty string")
    if not isinstance(archive.get("archive_identity"), dict):
        errors.append("archive archive_identity must be an object")
    if not isinstance(archive.get("rule_increment"), dict):
        errors.append("archive rule_increment must be an object")
    if not isinstance(archive.get("base"), dict) or (not baseline and not isinstance(archive.get("candidate"), dict)):
        errors.append("archive base and candidate must be objects")
    if not isinstance(archive.get("entry_scope"), list):
        errors.append("archive entry_scope must be a list")
    for field in ("confirmation_refs", "evidence_refs", "result_locations"):
        values = archive.get(field)
        if not isinstance(values, list) or any(not isinstance(item, str) or not item.strip() for item in values):
            errors.append(f"archive {field} must be a list of non-empty references")
    if not isinstance(archive.get("confirmation_refs"), list) or not archive.get("confirmation_refs"):
        errors.append("archive must record confirmation_refs")
    if not isinstance(archive.get("result_locations"), list) or not archive.get("result_locations"):
        errors.append("archive must record result_locations")
    if not baseline:
        if not isinstance(archive.get("gate_ref"), str) or not archive["gate_ref"].strip():
            errors.append("archive gate_ref must be a versioned GATE reference")
        elif not VERSIONED_REF.fullmatch(archive["gate_ref"]):
            errors.append("archive gate_ref must be a versioned GATE reference")
    elif archive.get("gate_ref") is not None:
        errors.append("baseline archive must not declare gate_ref")
    guard_results = archive.get("guard_results")
    if not isinstance(guard_results, dict):
        errors.append("archive guard_results must be an object")
    else:
        for guard in ("increment_gate", "index", "archive"):
            if guard_results.get(guard) != "Pass":
                errors.append(f"archive guard_results.{guard} must be Pass")
    return errors


def validate_merge(
    increment: Any,
    archive: Any,
    impact: Any,
    gate: Any,
    evidence_paths: list[Path] | None = None,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(increment, dict):
        return ["rule increment must be a JSON object"]
    if not isinstance(archive, dict):
        return ["archive must be a JSON object"]
    if not isinstance(impact, dict):
        return ["impact notice must be a JSON object"]
    baseline = increment.get("work_kind") == "baseline"
    root = Path(__file__).resolve().parent
    increment_validator = _load("rule_increment_validator", root / "validate_rule_increment.py")
    impact_validator = _load("rule_impact_validator", root / "validate_rule_impact.py")
    errors.extend(increment_validator.validate(
        increment,
        gate,
        evidence_paths or [],
        require_ready_status=False,
    ))
    if increment.get("status") != "Merged":
        errors.append("rule merge completion requires increment status Merged")
    increment_ref = _increment_ref(increment)
    errors.extend(impact_validator.validate_impact(impact, increment_ref))
    archive_errors = _archive_errors(archive, baseline=baseline)
    errors.extend(archive_errors)
    if archive_errors:
        return errors
    expected_identity = increment.get("archive_identity")
    if _tuple(archive.get("archive_identity")) != _tuple(expected_identity):
        errors.append("archive identity must exactly match increment archive_identity")
    expected_increment = {"id": increment.get("id"), "version": increment.get("version")}
    if _tuple(archive.get("rule_increment")) != _tuple(expected_increment):
        errors.append("archive rule_increment must exactly match increment id/version")
    for field in (("change", "base", "baseline") if baseline else ("change", "base", "candidate")):
        if _tuple(archive.get(field)) != _tuple(increment.get(field)):
            errors.append(f"archive {field} must exactly match increment {field}")
    if _tuple(archive.get("entry_scope")) != _tuple(increment.get("entry_scope")):
        errors.append("archive entry_scope must exactly match increment entry_scope in order")
    archive_evidence = archive.get("evidence_refs")
    gate_evidence = gate.get("evidence_refs") if isinstance(gate, dict) else None
    if baseline:
        record = increment.get("baseline")
        gate_evidence = record.get("evidence_refs") if isinstance(record, dict) else None
    if (isinstance(archive_evidence, list) and all(isinstance(ref, str) for ref in archive_evidence)
            and isinstance(gate_evidence, list) and all(isinstance(ref, str) for ref in gate_evidence)):
        if len(archive_evidence) != len(set(archive_evidence)):
            errors.append("archive evidence_refs must not contain duplicates")
        if len(gate_evidence) != len(set(gate_evidence)):
            errors.append("gate evidence_refs must not contain duplicates")
        if set(archive_evidence) != set(gate_evidence):
            errors.append("archive evidence_refs must match the supplied baseline or GATE evidence_refs")
    confirmation = increment.get("confirmation")
    if not isinstance(confirmation, dict):
        errors.append("increment confirmation must be an object")
    else:
        expected_confirmation_refs = confirmation.get("basis")
        if _tuple(archive.get("confirmation_refs")) != _tuple(expected_confirmation_refs):
            errors.append("archive confirmation_refs must exactly match increment confirmation basis")
    gate_ref = archive.get("gate_ref")
    if isinstance(gate_ref, str) and VERSIONED_REF.fullmatch(gate_ref):
        expected_gate_id = gate_ref.rsplit("@", 1)[0]
        if not expected_gate_id.startswith("GATE-"):
            errors.append("archive gate_ref must reference a GATE id")
        if isinstance(gate, dict):
            actual_gate_ref = f"{gate.get('id')}@{_version_ref(gate.get('version'))}"
            if actual_gate_ref != gate_ref:
                errors.append("archive gate_ref must match the supplied GATE id/version")
    sources = impact.get("sources")
    if not isinstance(sources, list) or increment_ref not in sources:
        errors.append("impact sources must include the merged RULEINC reference")
    inputs = impact.get("inputs") if isinstance(impact.get("inputs"), list) else []
    required_inputs = {
        f"{item.get('rule_id')}@{_version_ref(item.get('version'))}"
        for item in increment.get("entry_scope", []) if isinstance(item, dict)
    }
    missing_inputs = sorted(required_inputs - {item for item in inputs if isinstance(item, str)})
    if missing_inputs:
        errors.append("impact inputs must cover every increment entry version: " + ", ".join(missing_inputs))
    if not impact.get("unknown_consumer_boundaries"):
        errors.append("merged rule impact must state unknown consumer boundaries")
    known_consumers = impact.get("known_consumers")
    if not isinstance(known_consumers, list):
        errors.append("merged rule impact known_consumers must be a list")
    elif not known_consumers:
        boundaries = impact.get("unknown_consumer_boundaries")
        if not isinstance(boundaries, list) or not boundaries:
            errors.append("merged rule impact with no known consumers must state an explicit empty boundary")
        else:
            boundary_text = " ".join(str(item).casefold() for item in boundaries)
            if not any(term in boundary_text for term in EMPTY_BOUNDARY_TERMS):
                errors.append("merged rule impact known_consumers must be non-empty or explicitly unbounded")
    if not impact.get("expected_outputs"):
        errors.append("merged rule impact must name expected reassessment outputs")
    if impact.get("status") != "Prepared":
        errors.append("merged rule impact must remain Prepared until dev-orch acts")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("increment", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("impact", type=Path)
    parser.add_argument("--evidence", type=Path, nargs="+", help="all EVD documents referenced by the gate")
    parser.add_argument("--gate", type=Path, help="exact versioned GATE used for this merge")
    args = parser.parse_args()
    try:
        increment = json.loads(args.increment.read_text(encoding="utf-8"))
        archive = json.loads(args.archive.read_text(encoding="utf-8"))
        impact = json.loads(args.impact.read_text(encoding="utf-8"))
        gate = json.loads(args.gate.read_text(encoding="utf-8")) if args.gate else None
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: unable to read input: {exc}", file=sys.stderr)
        return 2
    if (not isinstance(increment, dict) or increment.get("work_kind") != "baseline") and (args.gate is None or not args.evidence):
        parser.error("change merge requires --gate and --evidence")
    errors = validate_merge(increment, archive, impact, gate, args.evidence)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("valid merged rule increment, archive and impact notice")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
