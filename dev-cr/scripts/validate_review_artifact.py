#!/usr/bin/env python3
"""Validate DEV-SUITE-7.x and 8.x code-review artifacts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


COMMON = {
    "protocol_version", "id", "type", "change", "version", "status", "owner",
    "sources", "applies_to", "risks", "evidence", "updated_at",
}
SUPPORTED_PROTOCOLS = {"DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"}
PROTOCOLS_8 = ("DEV-SUITE-8.0", "DEV-SUITE-8.1")
REQUIRED = {
    "review_scope", "base", "head", "imp_refs", "build_refs", "requirement_refs", "design_refs",
    "test_refs", "files_reviewed", "generated_or_external", "findings", "required_actions",
    "verification_requirements", "limitations", "handoff_refs",
}
REQUIRED_8_0 = {"reviewer", "implementation_actors", "independence"}
STATUSES = {"Planned", "InReview", "Approved", "ChangesRequested", "Blocked", "Superseded"}
INDEPENDENCE_STATUSES = {"Independent", "CompensatingControls", "NotEstablished"}
FINDING_STATUSES = {"Open", "Addressed", "AcceptedRisk", "Invalid", "Superseded"}
FINDING_SEVERITIES = {"P0", "P1", "P2"}


def _timestamp(value: Any) -> bool:
    return isinstance(value, str) and bool(
        re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value)
    )


def _non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _has_reference(value: Any) -> bool:
    if isinstance(value, list):
        return bool(value) and all(_has_reference(item) for item in value)
    if isinstance(value, dict):
        return any(_has_reference(item) for key, item in value.items()
                   if key not in {"note", "notes", "description", "comment", "status", "label"})
    return _non_empty_string(value)


def _string_list(value: Any, *, non_empty: bool = True) -> bool:
    return isinstance(value, list) and (bool(value) or not non_empty) and all(_non_empty_string(item) for item in value)


def _validate_finding(finding: Any, index: int, document: dict[str, Any], errors: list[str]) -> None:
    field = f"findings[{index}]"
    if not isinstance(finding, dict):
        errors.append(f"{field} must be an object")
        return
    if not _non_empty_string(finding.get("id")):
        errors.append(f"{field}.id must be a non-empty string")
    severity = finding.get("severity")
    status = finding.get("status")
    if not isinstance(severity, str) or severity not in FINDING_SEVERITIES:
        errors.append(f"{field}.severity must be P0, P1, or P2")
    if not isinstance(status, str) or status not in FINDING_STATUSES:
        errors.append(f"{field}.status must be Open, Addressed, AcceptedRisk, Invalid, or Superseded")
        return

    if (document.get("protocol_version") in PROTOCOLS_8
            and document.get("status") in ("Blocked", "ChangesRequested")
            and status == "Open" and severity in ("P0", "P1")
            and not _has_reference(finding.get("finding_ref"))):
        for key in ("location", "trigger", "impact", "evidence", "remediation"):
            if not _has_reference(finding.get(key)):
                errors.append(f"{field}.{key} is required unless finding_ref identifies the full finding")

    if status in {"Addressed", "Invalid", "Superseded"}:
        resolution = finding.get("resolution")
        if not isinstance(resolution, dict) or not _non_empty_string(resolution.get("reason")) or not _string_list(resolution.get("evidence")):
            errors.append(f"{field}.{status} requires resolution.reason and non-empty resolution.evidence")
        if status == "Superseded" and not _non_empty_string(finding.get("superseded_by")):
            errors.append(f"{field}.Superseded requires superseded_by")

    if status != "AcceptedRisk":
        return
    acceptance = finding.get("risk_acceptance")
    if not isinstance(acceptance, dict):
        errors.append(f"{field}.AcceptedRisk requires risk_acceptance")
        return
    for key in ("accepted_by", "reason"):
        if not _non_empty_string(acceptance.get(key)):
            errors.append(f"{field}.risk_acceptance.{key} must be a non-empty string")
    for key in ("invalidates_when", "evidence"):
        if not _string_list(acceptance.get(key)):
            errors.append(f"{field}.risk_acceptance.{key} must be a non-empty list of strings")
    if not _string_list(acceptance.get("compensating_controls"), non_empty=False):
        errors.append(f"{field}.risk_acceptance.compensating_controls must be a list of strings")
    authority = acceptance.get("authority")
    level = authority.get("level") if isinstance(authority, dict) else None
    if not isinstance(level, str) or level not in {"project-risk-owner", "elevated-risk-owner"}:
        errors.append(f"{field}.risk_acceptance.authority.level must identify project-risk-owner or elevated-risk-owner")
    if not isinstance(authority, dict) or not _string_list(authority.get("evidence")):
        errors.append(f"{field}.risk_acceptance.authority.evidence must cite permission evidence")
    if severity == "P0" and level != "elevated-risk-owner":
        errors.append(f"{field}.P0 AcceptedRisk requires elevated-risk-owner authority")
    scope = acceptance.get("scope")
    if not isinstance(scope, dict) or any(
        not _non_empty_string(scope.get(key)) or scope.get(key) != document.get(key) for key in ("base", "head")
    ):
        errors.append(f"{field}.risk_acceptance.scope must match the review base/head")
    expiry = acceptance.get("expires_at")
    if not _timestamp(expiry):
        errors.append(f"{field}.risk_acceptance.expires_at must be an ISO-8601 timestamp with timezone")
    elif _timestamp(document.get("updated_at")):
        try:
            if datetime.fromisoformat(expiry.replace("Z", "+00:00")) <= datetime.fromisoformat(document["updated_at"].replace("Z", "+00:00")):
                errors.append(f"{field}.risk_acceptance must remain unexpired at review updated_at")
        except ValueError:
            errors.append(f"{field}.risk_acceptance requires valid calendar timestamps")


def _check_successors(findings: list, document: dict, errors: list[str]) -> None:
    """Follow local successors once. Other reviews require separate evidence."""
    review_id = document.get("id")
    version = str(document.get("version")).removeprefix("v")
    edges = {}
    for finding in findings:
        if not isinstance(finding, dict) or finding.get("status") != "Superseded":
            continue
        start, target = finding.get("id"), finding.get("superseded_by")
        if _non_empty_string(start) and _non_empty_string(target):
            edges[start] = target.removeprefix(f"{review_id}@v{version}/")
    for start in list(edges):
        node = start
        path = set()
        while node in edges:
            path.add(node)
            node = edges.pop(node)
        if node in path:
            errors.append(f"superseded_by cycle at finding {node}")


def _validate_actor(value: Any, field: str, errors: list[str]) -> dict[str, str] | None:
    if not isinstance(value, dict):
        errors.append(f"{field} must be an object")
        return None
    for key in ("identity", "role", "execution_context"):
        if not _non_empty_string(value.get(key)):
            errors.append(f"{field}.{key} must be a non-empty string")
    return value


def validate_artifact(document: Any) -> list[str]:
    if not isinstance(document, dict):
        return ["artifact must be a JSON object"]
    errors: list[str] = []
    missing = sorted((COMMON | REQUIRED) - document.keys())
    protocol = document.get("protocol_version")
    if protocol in PROTOCOLS_8:
        missing.extend(sorted(REQUIRED_8_0 - document.keys()))
    if missing:
        errors.append("missing required fields: " + ", ".join(sorted(set(missing))))
    if not isinstance(protocol, str) or protocol not in SUPPORTED_PROTOCOLS:
        errors.append("protocol_version must be one of: DEV-SUITE-7.0, DEV-SUITE-7.1, DEV-SUITE-8.0, DEV-SUITE-8.1")
    if document.get("type") != "code-review":
        errors.append("type must be code-review")
    if not isinstance(document.get("id"), str) or not re.fullmatch(r"REV-(?:PENDING-)?[A-Za-z0-9][A-Za-z0-9._-]*", document["id"]):
        errors.append("id must be a non-empty REV identifier")
    status = document.get("status")
    if not isinstance(status, str) or status not in STATUSES:
        errors.append("invalid code-review status")
    if not _timestamp(document.get("updated_at")):
        errors.append("updated_at must be an ISO-8601 timestamp with timezone")
    if not isinstance(document.get("version"), (str, int)) or isinstance(document.get("version"), bool):
        errors.append("version must be a string or integer")
    for field in ("change", "owner"):
        if not _non_empty_string(document.get(field)):
            errors.append(f"{field} must be a non-empty string")
    for field in ("sources", "applies_to", "risks", "evidence"):
        if field in document and document[field] is None:
            errors.append(f"{field} must not be null")

    findings = document.get("findings")
    if not isinstance(findings, list):
        errors.append("findings must be a list")
        findings = []
    finding_ids: set[str] = set()
    for index, finding in enumerate(findings):
        _validate_finding(finding, index, document, errors)
        if isinstance(finding, dict) and _non_empty_string(finding.get("id")):
            if finding["id"] in finding_ids:
                errors.append(f"duplicate finding id: {finding['id']}")
            finding_ids.add(finding["id"])
    open_high = [f for f in findings if isinstance(f, dict) and f.get("severity") in ("P0", "P1") and f.get("status", "Open") == "Open"]
    _check_successors(findings, document, errors)
    limitations = document.get("limitations")
    if not isinstance(limitations, list):
        errors.append("limitations must be a list")
    else:
        for index, item in enumerate(limitations):
            if _non_empty_string(item):
                continue
            if not isinstance(item, dict) or not item or not isinstance(item.get("blocking", False), bool):
                errors.append(f"limitations[{index}] must be text or a non-empty object with optional boolean blocking")
            elif status == "Approved" and item.get("blocking"):
                errors.append("Approved review must not contain blocking limitations")

    reviewer: dict[str, str] | None = None
    implementation_actors: list[dict[str, str]] = []
    independence: dict[str, Any] | None = None
    if protocol in PROTOCOLS_8:
        reviewer = _validate_actor(document.get("reviewer"), "reviewer", errors)
        raw_actors = document.get("implementation_actors")
        if not isinstance(raw_actors, list):
            errors.append("implementation_actors must be a list")
        else:
            for index, actor in enumerate(raw_actors):
                valid_actor = _validate_actor(actor, f"implementation_actors[{index}]", errors)
                if valid_actor is not None:
                    implementation_actors.append(valid_actor)

        raw_independence = document.get("independence")
        if not isinstance(raw_independence, dict):
            errors.append("independence must be an object")
        else:
            independence = raw_independence
            if not isinstance(independence.get("status"), str) or independence["status"] not in INDEPENDENCE_STATUSES:
                errors.append("independence.status must be Independent, CompensatingControls, or NotEstablished")
            basis = independence.get("basis")
            if not isinstance(basis, list) or not basis or not all(_non_empty_string(item) for item in basis):
                errors.append("independence.basis must be a non-empty list of evidence references")
            controls = independence.get("compensating_controls", [])
            if not isinstance(controls, list) or not all(_non_empty_string(item) for item in controls):
                errors.append("independence.compensating_controls must be a list of non-empty strings")

    if status == "Approved":
        if open_high:
            errors.append("Approved review must not contain open P0/P1 findings")
        for field in ("review_scope", "base", "head", "files_reviewed", "evidence"):
            if not _has_reference(document.get(field)):
                errors.append(f"Approved review requires non-empty {field}")
        if protocol in PROTOCOLS_8:
            if not implementation_actors:
                errors.append("Approved review requires at least one implementation actor")
            if independence is not None:
                independence_status = independence.get("status")
                if independence_status == "NotEstablished":
                    errors.append("Approved review requires established independence or compensating controls")
                if independence_status == "Independent" and reviewer is not None:
                    for actor in implementation_actors:
                        if reviewer.get("identity") == actor.get("identity"):
                            errors.append("Independent review requires a reviewer identity distinct from every implementation actor")
                            break
                        if reviewer.get("execution_context") == actor.get("execution_context"):
                            errors.append("Independent review requires a reviewer execution_context distinct from every implementation actor")
                            break
                if independence_status == "CompensatingControls" and not independence.get("compensating_controls"):
                    errors.append("CompensatingControls review requires non-empty compensating_controls")
    if status == "ChangesRequested" and not open_high:
        errors.append("ChangesRequested review requires an open P0/P1 finding")
    if status == "Blocked":
        blocking = document.get("blocking")
        if (not isinstance(blocking, dict) or not _non_empty_string(blocking.get("reason"))
                or not _has_reference(blocking.get("exit_conditions"))):
            errors.append("Blocked review requires blocking.reason and exit_conditions")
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
    print(f"valid code-review artifact: {document['id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
