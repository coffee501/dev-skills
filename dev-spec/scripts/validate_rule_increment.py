#!/usr/bin/env python3
"""Validate a rule increment and its versioned merge gate as one binding."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SUPPORTED_PROTOCOLS = {"DEV-SUITE-8.0", "DEV-SUITE-8.1"}
INCREMENT_STATUSES = {"Draft", "ReadyForMerge", "Merged", "Blocked", "Superseded", "MergeConflict"}
OPERATIONS = {"add", "modify", "remove", "rename"}
VERSIONED_REF = re.compile(r"^RULEINC-(?:PENDING-)?[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._+-]*$")
RULE_REF = re.compile(r"^RULE-[A-Za-z0-9][A-Za-z0-9._-]*$")
ARCHIVE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
GIT_COMMIT = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
VERSIONED_TARGET_REF = re.compile(r"^(?:VAL|DVAL)-[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._+-]*$")
EXACT_SCOPE_REF = re.compile(r"^[A-Za-z][A-Za-z0-9._:-]*(?:@[A-Za-z0-9][A-Za-z0-9._+-]*)?$")
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")
BASELINE_REF = re.compile(r"^[A-Za-z][A-Za-z0-9._:-]*@[A-Za-z0-9][A-Za-z0-9._:+-]*$")


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())

def _version(value: Any) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool) and value > 0) or (
        _text(value) and value.strip() != "0"
    )

def _timestamp(value: Any) -> bool:
    return _timestamp_value(value) is not None

def _timestamp_value(value: Any) -> datetime | None:
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
def _objects(value: Any, keys: tuple[str, ...]) -> bool:
    return isinstance(value, dict) and all(_text(value.get(key)) for key in keys)

def _candidate(value: Any) -> bool:
    return _objects(value, ("id", "version"))

def _scope_identity(value: Any) -> bool:
    return _text(value) or (
        _objects(value, ("locator",))
        and any(_text(value.get(key)) for key in ("version", "digest"))
    )

def _same_scope_identity(actual: Any, expected: Any) -> bool:
    if isinstance(actual, str) and isinstance(expected, str):
        return actual == expected
    if not isinstance(actual, dict) or not isinstance(expected, dict):
        return False
    if actual.get("locator") != expected.get("locator"):
        return False
    keys = [key for key in ("version", "digest") if _text(actual.get(key)) and _text(expected.get(key))]
    return bool(keys) and all(actual[key] == expected[key] for key in keys)

def _base(value: Any) -> bool:
    if not _objects(value, ("rule_library_version",)):
        return False
    if "external_snapshot" in value:
        if "commit" in value or "repository" in value:
            return False
        mappings = _load_validator(Path(__file__).with_name("validate_release_mappings.py"))
        return not mappings.snapshot_errors(value["external_snapshot"])
    return (
        _objects(value, ("repository", "commit"))
        and GIT_COMMIT.fullmatch(str(value.get("commit", ""))) is not None
    )

def _version_ref(version: Any) -> str:
    return f"v{version}" if isinstance(version, int) and not isinstance(version, bool) else str(version)


def _scope(value: Any, label: str = "entry_scope") -> list[str]:
    errors: list[str] = []
    if not isinstance(value, list) or not value:
        return [f"{label} must be a non-empty list"]
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(value):
        item_label = f"{label}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_label} must be an object")
            continue
        if set(item) != {"rule_id", "version", "operation"}:
            errors.append(f"{item_label} must contain exactly rule_id, version and operation")
        if not _text(item.get("rule_id")) or not RULE_REF.fullmatch(item.get("rule_id", "")):
            errors.append(f"{item_label}.rule_id must be a RULE identifier")
        if not _version(item.get("version")):
            errors.append(f"{item_label}.version must identify a non-zero entry version")
        if not _text(item.get("operation")) or item["operation"] not in OPERATIONS:
            errors.append(f"{item_label}.operation must be one of add, modify, remove, rename")
        key = (str(item.get("rule_id")), _version_ref(item.get("version")))
        if key in seen:
            errors.append(f"{item_label} duplicates rule_id/version {key[0]}@{key[1]}")
        seen.add(key)
    return errors

def valid_rule_scope(base: Any, entries: Any) -> bool:
    """Validate the immutable baseline and ordered rule entries in a handoff."""
    return _base(base) and not _scope(entries)


def _refs(value: Any, label: str, pattern: re.Pattern[str] | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, list) or not value:
        return [f"{label} must be a non-empty list"]
    for index, item in enumerate(value):
        if not _text(item):
            errors.append(f"{label}[{index}] must be a non-empty reference")
        elif pattern is not None and not pattern.fullmatch(item):
            errors.append(f"{label}[{index}] must be a versioned reference")
    return errors

def _increment_errors(document: Any) -> list[str]:
    if not isinstance(document, dict):
        return ["rule increment must be a JSON object"]
    errors: list[str] = []
    baseline = document.get("work_kind") == "baseline"
    required = {
        "protocol_version", "id", "type", "change", "version", "status", "owner",
        "base", "entry_scope", "confirmation", "archive_identity",
        "sources", "applies_to", "evidence", "risks", "updated_at",
    }
    required.add("baseline" if baseline else "candidate")
    missing = sorted(required - document.keys())
    if missing:
        errors.append("rule increment missing fields: " + ", ".join(missing))
    if document.get("type") != "rule-increment":
        errors.append("type must be rule-increment")
    if document.get("protocol_version") not in SUPPORTED_PROTOCOLS:
        errors.append("unsupported rule increment protocol_version")
    artifact_id = document.get("id")
    if not _text(artifact_id) or not re.fullmatch(r"RULEINC-(?:PENDING-)?[A-Za-z0-9][A-Za-z0-9._-]*", artifact_id):
        errors.append("id must start with RULEINC-")
    for field in ("change", "owner"):
        if not _text(document.get(field)):
            errors.append(f"{field} must be a non-empty string")
    if not _version(document.get("version")):
        errors.append("version must identify a non-zero increment version")
    if document.get("status") not in INCREMENT_STATUSES:
        errors.append("status is not a supported rule increment status")
    if not _base(document.get("base")):
        errors.append("base requires rule_library_version and either repository with immutable commit or external_snapshot with system, locator and sha256 digest")
    if document.get("work_kind", "change") not in ("change", "baseline"):
        errors.append("work_kind must be change or baseline")
    # Only the formal scope is restricted. Its supporting evidence can include observations.
    for label, subject in (("increment", document), ("confirmation", document.get("confirmation")),
                           ("baseline", document.get("baseline"))):
        if isinstance(subject, dict) and subject.get("fact_kind", "specification") != "specification":
            errors.append(f"{label}.fact_kind must be specification when supplied")
    if not baseline and not _candidate(document.get("candidate")):
        errors.append("candidate must bind id and version")
    if baseline:
        record = document.get("baseline")
        if not isinstance(record, dict):
            errors.append("baseline must be an object")
        else:
            if not _text(record.get("system_version")):
                errors.append("baseline.system_version must identify an existing system version")
            if not _text(record.get("authority_ref")) or not BASELINE_REF.fullmatch(record.get("authority_ref", "")):
                errors.append("baseline.authority_ref must be a versioned project authority reference")
            errors.extend(_refs(record.get("evidence_refs"), "baseline.evidence_refs", BASELINE_REF))
            refs = record.get("evidence_refs")
            if isinstance(refs, list) and all(isinstance(ref, str) for ref in refs) and len(refs) != len(set(refs)):
                errors.append("baseline.evidence_refs must not contain duplicates")
        entries = document.get("entry_scope")
        if isinstance(entries, list) and any(isinstance(item, dict) and item.get("operation") != "add" for item in entries):
            errors.append("baseline only permits adding documented existing rules")
    errors.extend(_scope(document.get("entry_scope")))
    if not isinstance(document.get("sources"), list) or not document["sources"]:
        errors.append("sources must be a non-empty list")
    else:
        for index, source in enumerate(document["sources"]):
            if not _text(source):
                errors.append(f"sources[{index}] must be a non-empty reference")
            elif not EXACT_SCOPE_REF.fullmatch(source) or (
                not baseline and source.startswith("AC-") and not BASELINE_REF.fullmatch(source)
            ):
                errors.append(f"sources[{index}] must be a versioned source reference")
    scope = _applies_to(document)
    if not all(_scope_identity(scope.get(field)) for field in ("target", "environment")):
        errors.append("applies_to must bind target and environment")
    for field in ("evidence", "risks"):
        if not isinstance(document.get(field), list):
            errors.append(f"{field} must be a list")
    if not _timestamp(document.get("updated_at")):
        errors.append("updated_at must be an ISO-8601 timestamp with timezone")
    confirmation = document.get("confirmation")
    if not isinstance(confirmation, dict):
        errors.append("confirmation must be an object")
    else:
        if confirmation.get("status") != "Confirmed":
            errors.append("merge requires confirmation.status Confirmed")
        for field in ("confirmed_by",):
            if not _text(confirmation.get(field)):
                errors.append(f"confirmation.{field} must be a non-empty string")
        if not _timestamp(confirmation.get("confirmed_at")):
            errors.append("confirmation.confirmed_at must be an ISO-8601 timestamp with timezone")
        updated_at = _timestamp_value(document.get("updated_at"))
        confirmed_at = _timestamp_value(confirmation.get("confirmed_at"))
        if updated_at is not None and confirmed_at is not None and confirmed_at > updated_at:
            errors.append("confirmation.confirmed_at must not be later than increment updated_at")
        errors.extend(_refs(confirmation.get("scope"), "confirmation.scope", EXACT_SCOPE_REF))
        errors.extend(_refs(confirmation.get("basis"), "confirmation.basis", BASELINE_REF if baseline else None))
    archive = document.get("archive_identity")
    if not isinstance(archive, dict):
        errors.append("archive_identity must be an object")
    else:
        if set(archive) != {"id", "version"}:
            errors.append("archive_identity must contain exactly id and version")
        if not _text(archive.get("id")) or not ARCHIVE_ID.fullmatch(archive.get("id", "")):
            errors.append("archive_identity.id must be a stable path-safe identity")
        if not _version(archive.get("version")):
            errors.append("archive_identity.version must be non-zero")
    if not baseline and document.get("status") in ("ReadyForMerge", "Merged"):
        if not _acceptance_pairs(document):
            errors.append("rule_acceptance must cover each rule and all versioned AC sources")
        if isinstance(confirmation, dict):
            errors.extend(_source_errors(document, confirmation.get("rule_sources")))
    entry_scope = document.get("entry_scope")
    confirmation_scope = confirmation.get("scope") if isinstance(confirmation, dict) else None
    if isinstance(entry_scope, list) and isinstance(confirmation_scope, list):
        for item in entry_scope:
            if isinstance(item, dict) and _text(item.get("rule_id")) and item["rule_id"] not in confirmation_scope:
                errors.append("confirmation.scope must cover every entry_scope.rule_id")
    return errors

def _load_validator(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def _load_dev_val_validator():
    return _load_validator(Path(__file__).resolve().parents[2] / "dev-val/scripts/validate_artifact.py")

def _gate_errors(document: Any, checked_at: datetime | None) -> list[str]:
    if not isinstance(document, dict):
        return ["gate must be a JSON object"]
    errors: list[str] = []
    if document.get("type") != "validation-gate":
        errors.append("gate type must be validation-gate")
    if document.get("protocol_version") not in SUPPORTED_PROTOCOLS:
        errors.append("unsupported gate protocol_version")
    if document.get("status") != "Pass":
        errors.append("merge requires a Pass gate")
    try:
        errors.extend(_load_dev_val_validator().validate_artifact(document, risk_check_at=checked_at))
    except Exception as exc:
        errors.append(f"authoritative dev-val gate validation unavailable: {exc}")
    return errors

def _same(left: Any, right: Any) -> bool:
    return left == right

def _binding_errors(
    increment: dict[str, Any],
    gate: dict[str, Any],
    *,
    require_ready_status: bool,
) -> list[str]:
    errors: list[str] = []
    raw_version = increment.get("version")
    version_ref = _version_ref(raw_version)
    increment_ref = str(increment.get("id")) + "@" + version_ref
    if gate.get("rule_increment_ref") != increment_ref:
        errors.append("gate rule_increment_ref does not match increment id/version")
    for field in ("candidate", "base"):
        if not _same(increment.get(field), gate.get(field)):
            errors.append(f"gate {field} does not exactly match increment {field}")
    increment_scope = _applies_to(increment)
    gate_scope = _applies_to(gate)
    for field in ("target", "environment"):
        if gate_scope.get(field) != increment_scope.get(field):
            errors.append(f"gate applies_to.{field} does not match increment applies_to.{field}")
    if increment.get("entry_scope") != gate.get("rule_entry_scope"):
        errors.append("gate rule_entry_scope must exactly match increment entry_scope in order")
    if increment.get("change") != gate.get("change"):
        errors.append("gate change must match increment change")
    required_status = "ReadyForMerge" if require_ready_status else "Merged"
    if increment.get("status") != required_status:
        if require_ready_status:
            errors.append("merge requires increment status ReadyForMerge")
        else:
            errors.append("merge completion requires increment status Merged")
    return errors

def _evidence_ref(document: dict[str, Any]) -> str | None:
    evidence_id = document.get("id")
    version = document.get("version")
    if not isinstance(evidence_id, str) or not isinstance(version, (str, int)) or isinstance(version, bool):
        return None
    suffix = f"v{version}" if isinstance(version, int) else str(version)
    return f"{evidence_id}@{suffix}"


def _applies_to(document: dict[str, Any]) -> dict[str, Any]:
    applies_to = document.get("applies_to")
    return applies_to if isinstance(applies_to, dict) else {}


def _candidate_version_matches(value: Any, candidate: dict[str, Any], target: Any) -> bool:
    version = candidate.get("version")
    if not _text(version):
        return False
    if isinstance(value, str):
        return value == version
    if not isinstance(value, dict):
        return False
    locator = target.get("locator") if isinstance(target, dict) else candidate.get("id")
    if value.get("locator") != locator:
        return False
    if isinstance(target, dict) and target.get("version") == version:
        return _same_scope_identity(value, target)
    return version == (
        value["version"] if _text(value.get("version")) else value.get("digest")
    )


def _list(value):
    return value if isinstance(value, list) else []


def _entry_refs(increment):
    return {f"{item.get('rule_id')}@{_version_ref(item.get('version'))}"
               for item in _list(increment.get("entry_scope")) if isinstance(item, dict)}


def _source_errors(increment, mapping):
    """Check independently confirmed origins without deriving approval from sources."""
    entries = _entry_refs(increment)
    sources = {ref for ref in _list(increment.get("sources")) if _text(ref)}
    if {ref for ref in sources if ref.startswith("RULE-")} != entries:
        return ["sources must match all versioned rules in entry_scope"]
    if not isinstance(mapping, dict) or set(mapping) != entries:
        return ["confirmation.rule_sources must bind every versioned rule"]
    non_origins = {
        "CHG", "HOF", "LCV", "WIT", "SWI", "CTX", "CTXF", "CTXP", "CTXG",
        "RULE", "AC", "RULEINC", "DEC", "MOD", "FLOW", "VAL", "DET", "DDEC",
        "DATA", "MIG", "API", "EVT", "JOB", "CFG", "DVAL", "FIA", "IMP", "BUILD",
        "REV", "TSC", "TC", "TDP", "TD", "TENV", "TCOND", "AUT", "RUN", "EVD",
        "DEFECT", "GATE", "ARCH", "CONF",
    }
    origins = set()
    for rule, refs in mapping.items():
        if _refs(refs, "origins", BASELINE_REF) or any(
            ref.partition("-")[0].upper() in non_origins or ref not in sources
            or (ref.startswith("REQ-") and not re.fullmatch(r"REQ-[A-Za-z0-9][A-Za-z0-9._-]*", ref.split("@")[0]))
            for ref in refs
        ) or len(set(refs)) != len(refs):
            return [f"confirmation.rule_sources[{rule}] requires distinct versioned origins in sources"]
        origins.update(refs)
    if any(ref.startswith("REQ-") and ref not in origins for ref in sources):
        return ["REQ sources must be bound in confirmation.rule_sources"]
    return []


def _acceptance_pairs(increment):
    """Resolve required pairs from the confirmed increment, independently of the gate."""
    entries = _entry_refs(increment)
    criteria = {ref for ref in _list(increment.get("sources"))
                if isinstance(ref, str) and ref.startswith("AC-") and BASELINE_REF.fullmatch(ref)}
    if len(entries) == 1 and "rule_acceptance" not in increment:
        return {(rule, ac) for rule in entries for ac in criteria}
    mapping = increment.get("rule_acceptance")
    if not isinstance(mapping, dict) or set(mapping) != entries:
        return set()
    pairs = set()
    for rule, refs in mapping.items():
        if not _list(refs) or any(not _text(ac) or ac not in criteria for ac in refs):
            return set()
        pairs.update((rule, ac) for ac in refs)
    return pairs if {ac for _, ac in pairs} == criteria else set()


def _coverage_errors(increment, gate, documents):
    required = _acceptance_pairs(increment)
    if not required:
        return []  # Invalid acceptance mapping already reported by validate_increment.
    rows = _list(gate.get("rule_coverage"))
    if not rows:
        return ["gate rule_coverage must trace each changed rule to evidence"]
    # dev-val separately enforces Pass or a current, target-scoped risk acceptance.
    results = {item["target_ref"]: _list(item.get("evidence_refs"))
               for item in _list(gate.get("target_results"))
               if isinstance(item, dict) and _text(item.get("target_ref"))
               and item["target_ref"] in _list(gate.get("validation_targets"))}
    errors = []
    covered = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not all(_text(row.get(key)) for key in
                ("rule_ref", "ac_ref", "test_ref", "target_ref")):
            errors.append(f"invalid rule_coverage[{index}]")
            continue
        rule, ac, test, target = (row[k] for k in ("rule_ref", "ac_ref", "test_ref", "target_ref"))
        if (rule, ac) not in required or not test.startswith("TC-") or not BASELINE_REF.fullmatch(test):
            errors.append(f"rule_coverage[{index}] must use an applicable rule, AC and versioned TC")
            continue
        if not any(ac in _list(ev.get("expected_sources")) and test in _list(ev.get("test_refs"))
                   for ref in results.get(target, []) if _text(ref)
                   for ev in [documents.get(ref, {})]):
            errors.append(f"rule_coverage[{index}] missing target evidence for {rule}/{ac}/{test}/{target}")
            continue
        covered.add((rule, ac))
    for rule, ac in sorted(required - covered):
        errors.append(f"rule_coverage missing {rule}/{ac}")
    return errors


def _evidence_errors(
    increment: dict[str, Any],
    gate: dict[str, Any],
    paths: list[Path],
    *,
    checked_at: datetime | None,
) -> list[str]:
    errors: list[str] = []
    documents: dict[str, dict[str, Any]] = {}
    for path in paths:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"unable to read evidence {path}: {exc}")
            continue
        ref = _evidence_ref(document) if isinstance(document, dict) else None
        if ref is None:
            errors.append(f"{path} has no usable evidence id/version")
            continue
        if ref in documents:
            errors.append(f"duplicate evidence document identity: {ref}")
            continue
        documents[ref] = document

    gate_refs = gate.get("evidence_refs")
    referenced = {ref for ref in gate_refs if isinstance(ref, str)} if isinstance(gate_refs, list) else set()
    errors.extend(_coverage_errors(increment, gate, {k: documents[k] for k in referenced & documents.keys()}))
    missing = sorted(referenced - documents.keys())
    if missing:
        errors.append("missing evidence documents: " + ", ".join(missing))

    try:
        validator = _load_dev_val_validator()
    except Exception as exc:
        errors.append(f"authoritative dev-val evidence validation unavailable: {exc}")
        return errors

    candidate = increment.get("candidate")
    if not isinstance(candidate, dict):
        candidate = {}
    expected_scope = _applies_to(increment)
    expected_target = expected_scope.get("target")
    run_refs = gate.get("run_refs")
    assessed_at = _timestamp_value(gate.get("updated_at"))
    for ref in sorted(referenced & documents.keys()):
        evidence = documents[ref]
        if evidence.get("type") != "validation-evidence":
            errors.append(f"{ref} is not validation-evidence")
            continue
        try:
            evidence_errors = validator.validate_artifact(evidence)
        except Exception as exc:
            errors.append(f"evidence {ref} authoritative validation failed: {exc}")
            continue
        for error in evidence_errors:
            errors.append(f"evidence {ref}: {error}")
        evidence_updated_at = _timestamp_value(evidence.get("updated_at"))
        if assessed_at is not None and evidence_updated_at is not None and evidence_updated_at > assessed_at:
            errors.append(f"evidence {ref} updated_at must not be later than gate assessment time")
        if evidence.get("status") != "Valid":
            errors.append(f"evidence {ref} is not Valid")
            continue
        if evidence.get("change") != increment.get("change"):
            errors.append(f"evidence {ref} change does not match increment")
        if not isinstance(run_refs, list) or evidence.get("run_ref") not in run_refs:
            errors.append(f"evidence {ref} run_ref is not listed in gate run_refs")
        evidence_scope = _applies_to(evidence)
        targets, environment = validator.evidence_context(evidence)
        candidate_version_matches = _candidate_version_matches(
            targets.get("candidate_version"), candidate, expected_target
        )
        if "candidate_version" in evidence_scope and not candidate_version_matches:
            errors.append(f"evidence {ref} candidate_version does not match increment candidate")
        if "target" in targets:
            target_matches = _same_scope_identity(targets["target"], expected_target)
        elif "candidate_version" in targets:
            target_matches = candidate_version_matches and (
                not isinstance(expected_target, dict) or isinstance(targets["candidate_version"], dict)
            )
        else:
            target_matches = any(
                _candidate_version_matches(value, candidate, expected_target)
                for value in targets.values()
                if not isinstance(expected_target, dict) or isinstance(value, dict)
            )
        if not target_matches:
            errors.append(f"evidence {ref} target does not match increment target or candidate version")
        if not _same_scope_identity(environment, expected_scope.get("environment")):
            errors.append(f"evidence {ref} environment does not match increment applies_to")
        if "candidate" in evidence_scope:
            scope_candidate = evidence_scope["candidate"]
            if not isinstance(scope_candidate, dict) or any(
                scope_candidate.get(key) != candidate.get(key) for key in ("id", "version")
            ):
                errors.append(f"evidence {ref} candidate does not match increment candidate")
        elif "target" in targets and not candidate_version_matches:
            target_version = candidate.get("version")
            if isinstance(expected_target, dict):
                target_versions = (expected_target.get("version"), expected_target.get("digest"))
            else:
                target_versions = (expected_target,)
            if target_version not in target_versions:
                errors.append(f"evidence {ref} target does not identify the increment candidate")
        validity = evidence.get("validity")
        if not isinstance(validity, dict):
            continue
        freshness = validity.get("freshness_until")
        if freshness is None:
            continue
        fresh_until = _timestamp_value(freshness)
        if fresh_until is None:
            errors.append(f"evidence {ref} validity.freshness_until is not a valid timestamp")
        elif assessed_at is not None and fresh_until < assessed_at:
            errors.append(f"evidence {ref} is stale at gate assessment time")
        elif checked_at is not None and fresh_until < checked_at:
            errors.append(f"evidence {ref} is stale at pre-merge check time")
    return errors

def validate_increment(increment: Any) -> list[str]:
    return _increment_errors(increment)

def validate(
    increment: Any,
    gate: Any,
    evidence_paths: list[Path] | None = None,
    *,
    require_ready_status: bool = True,
    preview: bool = False,
) -> list[str]:
    checked_at = datetime.now(timezone.utc) if require_ready_status and not preview else None
    errors = validate_increment(increment)
    if isinstance(increment, dict) and increment.get("work_kind") == "baseline":
        if gate is not None:
            errors.append("baseline must not use a change gate")
        if evidence_paths:
            errors.append("baseline uses evidence references, not gate evidence documents")
        required_status = "ReadyForMerge" if require_ready_status else "Merged"
        if increment.get("status") != required_status:
            errors.append(f"baseline requires increment status {required_status}")
        return errors
    errors.extend(_gate_errors(gate, checked_at))
    if isinstance(increment, dict) and isinstance(gate, dict):
        errors.extend(_binding_errors(
            increment,
            gate,
            require_ready_status=require_ready_status,
        ))
        if not preview:
            errors.extend(_evidence_errors(increment, gate, evidence_paths or [], checked_at=checked_at))
    return errors

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("increment", type=Path)
    parser.add_argument("gate", type=Path, nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--evidence", type=Path, nargs="+", help="all EVD documents referenced by the gate")
    mode.add_argument("--preview", action="store_true", help="check binding only, without verifying merge readiness")
    args = parser.parse_args()
    try:
        increment = json.loads(args.increment.read_text(encoding="utf-8"))
        gate = json.loads(args.gate.read_text(encoding="utf-8")) if args.gate else None
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: unable to read input: {exc}", file=sys.stderr)
        return 2
    errors = validate(increment, gate, args.evidence, preview=args.preview)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    if args.preview:
        print("valid rule increment and gate binding (preview only; merge readiness not verified)")
    else:
        print("valid rule increment and applicable pre-merge requirements")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
