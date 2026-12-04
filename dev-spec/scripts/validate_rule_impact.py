#!/usr/bin/env python3
"""Validate that a merged rule increment has a complete impact notice."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


RULEINC = re.compile(r"^RULEINC-(?:PENDING-)?[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._+-]*$")
RULE_VERSION = re.compile(r"^RULE-[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._+-]*$")
DOWNSTREAM_REF = re.compile(r"^(?:DEC|MOD|FLOW|DET|DDEC|DATA|MIG|API|EVT|JOB|CFG|IMP|BUILD|TSC|TC|AUT|EVD|GATE|VAL|DVAL|FIA)-[A-Za-z0-9][A-Za-z0-9._-]*(?:@[A-Za-z0-9][A-Za-z0-9._+-]*)?$")
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())

def _timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True

def _list(value: Any) -> bool:
    return isinstance(value, list)

def validate_impact(document: Any, ruleinc_ref: str | None = None) -> list[str]:
    if not isinstance(document, dict):
        return ["impact notice must be a JSON object"]
    errors: list[str] = []
    if document.get("type") != "handoff":
        errors.append("impact notice must use a handoff envelope")
    if document.get("status") != "Prepared":
        errors.append("impact notice must be Prepared until its target acts")
    if not _text(document.get("id")) or not document["id"].startswith("HOF-"):
        errors.append("impact notice must have a HOF id")
    if not _text(document.get("from")) or not _text(document.get("to")):
        errors.append("impact notice requires from and to")
    if not _text(document.get("reason")):
        errors.append("impact notice requires a reason")
    if not _timestamp(document.get("updated_at")):
        errors.append("impact notice requires a timezone-aware updated_at")
    if not isinstance(document.get("applies_to"), dict) or not document["applies_to"]:
        errors.append("impact notice requires non-empty applies_to")
    for field in ("inputs", "invalidated", "preserved_behavior", "expected_outputs", "decisions", "unresolved", "entry_conditions", "known_consumers", "unknown_consumer_boundaries", "risks", "evidence"):
        if not _list(document.get(field)):
            errors.append(f"{field} must be a list")
    sources = document.get("sources")
    if not _list(sources) or not sources or any(not _text(item) or not RULEINC.fullmatch(item) for item in sources):
        errors.append("sources must include a versioned RULEINC reference")
    elif ruleinc_ref and ruleinc_ref not in sources:
        errors.append("sources must include the merged RULEINC reference")
    inputs = document.get("inputs")
    if _list(inputs) and any(not _text(item) or not RULE_VERSION.fullmatch(item) for item in inputs):
        errors.append("inputs must include versioned RULE references")
    for field in ("invalidated", "preserved_behavior", "expected_outputs", "known_consumers", "unknown_consumer_boundaries"):
        value = document.get(field)
        if _list(value) and any(not _text(item) for item in value):
            errors.append(f"{field} must contain non-empty references")
    invalidated = document.get("invalidated")
    if _list(invalidated) and any(not _text(item) or not DOWNSTREAM_REF.fullmatch(item) for item in invalidated):
        errors.append("invalidated must contain versioned or stable downstream artifact references")
    if not inputs:
        errors.append("impact notice requires at least one affected rule input")
    assessment = document.get("impact_assessment")
    if "impact_assessment" not in document:
        if not invalidated:
            errors.append("impact notice requires at least one invalidated downstream candidate or an impact_assessment")
    elif not isinstance(assessment, dict):
        errors.append("impact_assessment must be an object")
    else:
        assessment_status = assessment.get("status")
        if assessment_status not in ("NeedsReassessment", "NoKnownImpact", "Unknown"):
            errors.append("impact_assessment.status must be NeedsReassessment, NoKnownImpact or Unknown")
        for field in ("scope", "basis"):
            value = assessment.get(field)
            if not isinstance(value, list) or not value or any(not _text(item) for item in value):
                errors.append(f"impact_assessment.{field} must be a non-empty list of references or descriptions")
        if assessment_status == "NeedsReassessment" and not invalidated:
            errors.append("NeedsReassessment requires at least one invalidated downstream candidate")
        if assessment_status == "NoKnownImpact" and invalidated:
            errors.append("NoKnownImpact requires an empty invalidated list")
    if not document.get("preserved_behavior"):
        errors.append("impact notice must state preserved behavior, even if only the archive boundary")
    if not document.get("expected_outputs"):
        errors.append("expected_outputs must name the required reassessment or revalidation outputs")
    if not document.get("unknown_consumer_boundaries"):
        errors.append("impact notice must state unknown consumer coverage boundaries")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("impact", type=Path)
    parser.add_argument("--ruleinc", required=True)
    args = parser.parse_args()
    try:
        document = json.loads(args.impact.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: unable to read impact notice: {exc}", file=sys.stderr)
        return 2
    errors = validate_impact(document, args.ruleinc)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("valid rule impact notice")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
