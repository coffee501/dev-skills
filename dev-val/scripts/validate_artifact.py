#!/usr/bin/env python3
"""Validate the minimum JSON contract for dev-val artifacts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


COMMON_FIELDS = {
    "protocol_version", "id", "type", "change", "version",
    "status", "owner", "sources", "applies_to", "risks", "evidence", "updated_at",
}
SUPPORTED_PROTOCOLS = {"DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"}

TYPE_RULES = {
    "validation-run": {
        "prefix": "RUN-",
        "statuses": {"Planned", "Ready", "Running", "Passed", "Failed", "Blocked", "Aborted"},
        "required": {"objective", "test_refs", "applies_to", "commands", "attempts", "cleanup"},
    },
    "validation-evidence": {
        "prefix": "EVD-",
        "statuses": {"Valid", "Expired", "Revoked"},
        "required": {
            "run_ref", "test_refs", "expected_sources", "observations",
            "raw_locators", "applies_to", "validity",
        },
    },
    "validation-defect": {
        "prefix": "DEFECT-",
        "statuses": {"Open", "Triaged", "Resolved", "Closed", "Superseded"},
        "required": {
            "run_ref", "evidence_refs", "test_refs", "classification",
            "observed_result", "route_to", "revalidation_conditions",
        },
    },
    "validation-gate": {
        "prefix": "GATE-",
        "statuses": {"NotAssessed", "Pass", "Fail", "Blocked", "Expired"},
        "required": {
            "confirmation", "applies_to", "rule_version", "validation_targets",
            "evidence_refs", "missing_or_expired", "failures", "reason",
            "invalidation_conditions",
        },
    },
}

FAILURE_CLASSES = {
    "ProductFailure", "TestDefect", "EnvironmentFailure", "DataSetupFailure",
    "DependencyFailure", "FlakySuspected", "PolicyBlocked", "Unknown",
}
GATE_8_0_REQUIRED = {
    "run_refs", "defect_refs", "target_results", "execution_summary",
    "unverified_scope", "quarantined_or_skipped", "risk_acceptances",
    "revalidation_conditions", "next_responsibility", "handoff_refs",
    "confirmation_record",
}
GATE_RESULTS = {"NotAssessed", "Pass", "Fail", "Blocked", "Expired"}
RULE_BINDING_FIELDS = {"rule_increment_ref", "candidate", "base", "rule_entry_scope"}
EXECUTION_SUMMARY_FIELDS = {
    "selected", "executed", "passed", "failed", "blocked", "skipped", "not_run",
}


def _non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _has_observation_content(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (bool, int, float)):
        return True
    if isinstance(value, dict):
        return any(
            (key == "actual" and item in (None, "", [], {})) or _has_observation_content(item)
            for key, item in value.items()
            if key not in {"note", "notes", "comment", "expected"}
        )
    if isinstance(value, list):
        return any(_has_observation_content(item) for item in value)
    return False


def _has_attempt_content(item: Any) -> bool:
    if _non_empty_string(item):
        return True
    if not isinstance(item, dict):
        return False
    # A planned command alone gives no evidence that execution started.
    metadata = {"command", "commands", "step", "steps", "reason", "id", "name"}
    return _has_observation_content({key: value for key, value in item.items() if key not in metadata})


def _explicitly_unexecuted(attempt: Any) -> bool:
    if isinstance(attempt, dict):
        return any(attempt.get(field) in ("Skipped", "NotRun") for field in ("status", "result"))
    return isinstance(attempt, str) and attempt.strip() in ("Skipped", "NotRun")


def _has_scope(value: Any) -> bool:
    if isinstance(value, list):
        return bool(value) and all(_has_scope(item) for item in value)
    if isinstance(value, dict):
        return any(_non_empty_string(key) and _has_scope(item) for key, item in value.items())
    return _non_empty_string(value)


def _bound_identity(value: Any) -> bool:
    return _non_empty_string(value) or (
        isinstance(value, dict) and _non_empty_string(value.get("locator"))
        and any(_non_empty_string(value.get(key)) for key in ("version", "digest"))
    )


def evidence_context(document: dict[str, Any]) -> tuple[dict[str, Any], Any]:
    scope = document.get("applies_to")
    if not isinstance(scope, dict):
        return {}, None
    candidate_keys = ("target", "candidate_version", "code_version", "build_version", "contract_version")
    targets = {key: scope[key] for key in candidate_keys if _bound_identity(scope.get(key))}
    environment = scope.get("environment", document.get("environment"))
    return targets, environment if _bound_identity(environment) else None


def _versioned_ref(value: Any, prefixes: tuple[str, ...] = ()) -> bool:
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z][A-Za-z0-9]*-(?:PENDING-)?[A-Za-z0-9][A-Za-z0-9._-]*"
        r"@(?:[A-Za-z0-9][A-Za-z0-9._+-]*|sha256:[A-Fa-f0-9]+)", value
    ):
        return False
    return value.rsplit("@", 1)[1] != "v" and (
        not prefixes or any(value.startswith(prefix + "-") for prefix in prefixes)
    )


def _bound_context(document: dict[str, Any], errors: list[str]) -> None:
    applies_to = document.get("applies_to")
    if not isinstance(applies_to, dict):
        errors.append("8.x evidence requires an applies_to object binding target and environment")
        return
    targets, environment = evidence_context(document)
    if not targets:
        errors.append("8.x evidence requires a non-empty target or candidate/code/build/contract version")
    if not environment:
        errors.append("8.x evidence requires a non-empty environment identity")


def _date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value
    ):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _accepted_scopes(
    document: dict[str, Any], errors: list[str], risk_check_at: datetime | None
) -> set[str]:
    accepted: set[str] = set()
    records = document.get("risk_acceptances", [])
    if not isinstance(records, list):
        errors.append("risk_acceptances must be a list")
        return accepted
    assessed_at = _date(document.get("updated_at"))
    for index, record in enumerate(records):
        label = f"risk_acceptances[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{label} must be a structured authorization record")
            continue
        valid = True
        for field in ("accepted_by", "authority", "reason", "tracking_ref"):
            if not isinstance(record.get(field), str) or not record[field].strip():
                errors.append(f"{label}.{field} must be a non-empty string")
                valid = False
        if (not _non_empty_string(record.get("rule_version"))
                or record["rule_version"] != document.get("rule_version")):
            errors.append(f"{label}.rule_version must match the gate rule_version")
            valid = False
        scope = record.get("scope")
        if not isinstance(scope, list) or not scope or any(not isinstance(ref, str) or not ref.strip() for ref in scope):
            errors.append(f"{label}.scope must be a non-empty list of exact issue or target references")
            valid = False
        conditions = record.get("invalidation_conditions")
        if not isinstance(conditions, list) or not conditions or any(not isinstance(item, str) or not item.strip() for item in conditions):
            errors.append(f"{label}.invalidation_conditions must be a non-empty list")
            valid = False
        expires_at = _date(record.get("expires_at"))
        if expires_at is None or assessed_at is None or expires_at <= assessed_at:
            errors.append(f"{label}.expires_at must be a valid timestamp after the gate assessment")
            continue
        if valid and (risk_check_at is None or expires_at > risk_check_at):
            accepted.update(scope)
    return accepted


def _validate_passing_gate(
    document: dict[str, Any], errors: list[str], risk_check_at: datetime | None
) -> None:
    accepted = _accepted_scopes(document, errors, risk_check_at)
    if document.get("status") != "Pass":
        return
    for field, prefixes in (("validation_targets", ("VAL", "DVAL")), ("run_refs", ("RUN",)), ("evidence_refs", ("EVD",))):
        values = document.get(field)
        if not isinstance(values, list) or not values or any(not _versioned_ref(ref, prefixes) for ref in values):
            errors.append(f"Pass gate requires non-empty versioned {field}")
    global_evidence = document.get("evidence_refs", [])
    results = document.get("target_results", [])
    for index, result in enumerate(results if isinstance(results, list) else []):
        if not isinstance(result, dict):
            continue
        target = result.get("target_ref")
        if result.get("result") != "Pass" and (not isinstance(target, str) or target not in accepted):
            errors.append(f"Pass gate requires target_results[{index}] to pass or have scoped risk acceptance")
        evidence = result.get("evidence_refs")
        if (not isinstance(evidence, list) or not evidence
                or any(not _versioned_ref(ref, ("EVD",)) for ref in evidence)
                or not isinstance(global_evidence, list)
                or any(ref not in global_evidence for ref in evidence)):
            errors.append(f"Pass gate target_results[{index}] requires versioned evidence listed in evidence_refs")
    issue_groups = [(field, document.get(field, [])) for field in (
        "missing_or_expired", "failures", "quarantined_or_skipped", "unverified_scope",
    )]
    issue_groups.extend(
        (f"target_results[{index}].unmet_conditions", result.get("unmet_conditions", []))
        for index, result in enumerate(results if isinstance(results, list) else []) if isinstance(result, dict)
    )
    for field, issues in issue_groups:
        if not isinstance(issues, list):
            errors.append(f"{field} must be a list")
            continue
        for issue in issues:
            ref = issue if isinstance(issue, str) else issue.get("id") if isinstance(issue, dict) else None
            if not isinstance(ref, str) or ref not in accepted:
                errors.append(f"Pass gate requires scoped risk acceptance for {field}: {ref!r}")


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_timestamp(value: Any) -> bool:
    return _date(value) is not None


def validate_artifact(document: Any, *, risk_check_at: datetime | None = None) -> list[str]:
    """Validate the artifact, optionally rechecking gate risk acceptance at a later time."""
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["artifact must be a JSON object"]

    artifact_type = document.get("type")
    rule = TYPE_RULES.get(artifact_type)
    if rule is None:
        return [f"unsupported artifact type: {artifact_type!r}"]

    missing = sorted((COMMON_FIELDS | rule["required"]) - document.keys())
    if artifact_type == "validation-gate" and document.get("protocol_version") in {"DEV-SUITE-8.0", "DEV-SUITE-8.1"}:
        missing.extend(sorted(GATE_8_0_REQUIRED - document.keys()))
        present_rule_bindings = RULE_BINDING_FIELDS & document.keys()
        if present_rule_bindings and len(present_rule_bindings) != len(RULE_BINDING_FIELDS):
            missing.extend(sorted(RULE_BINDING_FIELDS - document.keys()))
    if missing:
        errors.append("missing required fields: " + ", ".join(sorted(set(missing))))

    artifact_id = document.get("id")
    if not isinstance(artifact_id, str) or not re.fullmatch(re.escape(rule["prefix"]) + r"(?:PENDING-)?[A-Za-z0-9][A-Za-z0-9._-]*", artifact_id):
        errors.append(f"id must start with {rule['prefix']} and contain a suffix")

    if document.get("protocol_version") not in SUPPORTED_PROTOCOLS:
        errors.append("protocol_version must be one of: DEV-SUITE-7.0, DEV-SUITE-7.1, DEV-SUITE-8.0, DEV-SUITE-8.1")

    if not isinstance(document.get("status"), str) or document.get("status") not in rule["statuses"]:
        allowed = ", ".join(sorted(rule["statuses"]))
        errors.append(f"invalid status for {artifact_type}; expected one of: {allowed}")

    if not validate_timestamp(document.get("updated_at")):
        errors.append("updated_at must be an ISO-8601 timestamp with timezone")

    if not isinstance(document.get("change"), str) or not document["change"]:
        errors.append("change must be a non-empty string")

    if not isinstance(document.get("owner"), str) or not document["owner"]:
        errors.append("owner must be a non-empty string")
    for field in ("sources", "applies_to", "risks", "evidence"):
        if field in document and document[field] is None:
            errors.append(f"{field} must not be null")

    version = document.get("version")
    if not isinstance(version, (str, int)) or isinstance(version, bool):
        errors.append("version must be a string or integer")

    if artifact_type == "validation-run" and document.get("status") in ("Passed", "Failed"):
        attempts = document.get("attempts")
        if not isinstance(attempts, list) or not attempts or not all(map(_has_attempt_content, attempts)):
            errors.append("Passed or Failed run requires a non-empty list of actual attempts")
        elif all(map(_explicitly_unexecuted, attempts)):
            errors.append("Passed or Failed run cannot contain only Skipped or NotRun attempts")

    if artifact_type == "validation-defect" and document.get("classification") not in FAILURE_CLASSES:
        errors.append("invalid validation failure classification")

    if artifact_type == "validation-gate":
        confirmation = document.get("confirmation")
        if confirmation not in {"Suggested", "Confirmed"}:
            errors.append("confirmation must be Suggested or Confirmed")
        if document.get("protocol_version") in {"DEV-SUITE-8.0", "DEV-SUITE-8.1"}:
            confirmation_record = document.get("confirmation_record")
            if confirmation == "Suggested":
                if confirmation_record is not None:
                    errors.append("Suggested gate confirmation_record must be null")
            elif confirmation == "Confirmed":
                if not isinstance(confirmation_record, dict):
                    errors.append("Confirmed gate requires a confirmation_record object")
                else:
                    required_confirmation = {"confirmed_by", "confirmed_at", "scope", "basis"}
                    missing_confirmation = sorted(required_confirmation - confirmation_record.keys())
                    if missing_confirmation:
                        errors.append(
                            "confirmation_record missing required fields: " + ", ".join(missing_confirmation)
                        )
                    confirmed_by = confirmation_record.get("confirmed_by")
                    if not isinstance(confirmed_by, str) or not confirmed_by.strip():
                        errors.append("confirmation_record.confirmed_by must be a non-empty string")
                    if not validate_timestamp(confirmation_record.get("confirmed_at")):
                        errors.append("confirmation_record.confirmed_at must be an ISO-8601 timestamp with timezone")
                    scope = confirmation_record.get("scope")
                    if not _has_scope(scope):
                        errors.append("confirmation_record.scope must be a non-empty string, list, or object")
                    basis = confirmation_record.get("basis")
                    if (
                        not isinstance(basis, list)
                        or not basis
                        or any(not isinstance(item, str) or not item.strip() for item in basis)
                    ):
                        errors.append("confirmation_record.basis must be a non-empty list of non-empty references")

            for field in (
                "validation_targets", "run_refs", "evidence_refs", "defect_refs", "target_results",
                "unverified_scope", "revalidation_conditions", "handoff_refs",
            ):
                if field in document and not isinstance(document[field], list):
                    errors.append(f"{field} must be a list")

            present_rule_bindings = RULE_BINDING_FIELDS & document.keys()
            if present_rule_bindings:
                missing_rule_bindings = sorted(RULE_BINDING_FIELDS - document.keys())
                if missing_rule_bindings:
                    errors.append(
                        "rule-bound gate requires all rule binding fields: "
                        + ", ".join(missing_rule_bindings)
                    )
                if not isinstance(document.get("rule_increment_ref"), str) or not document.get("rule_increment_ref", "").strip():
                    errors.append("rule_increment_ref must be a versioned RULEINC reference")
                if not isinstance(document.get("candidate"), dict):
                    errors.append("candidate must be an object")
                if not isinstance(document.get("base"), dict):
                    errors.append("base must be an object")
                if not isinstance(document.get("rule_entry_scope"), list):
                    errors.append("rule_entry_scope must be a list")

            target_results = document.get("target_results")
            if isinstance(target_results, list):
                result_refs: list[str] = []
                for index, result in enumerate(target_results):
                    if not isinstance(result, dict):
                        errors.append(f"target_results[{index}] must be an object")
                        continue
                    required = {"target_ref", "result", "evidence_refs", "unmet_conditions"}
                    missing_result = sorted(required - result.keys())
                    if missing_result:
                        errors.append(
                            f"target_results[{index}] missing required fields: "
                            + ", ".join(missing_result)
                        )
                    target_ref = result.get("target_ref")
                    if not isinstance(target_ref, str) or not target_ref.strip():
                        errors.append(f"target_results[{index}].target_ref must be a non-empty string")
                    else:
                        result_refs.append(target_ref)
                    if not isinstance(result.get("result"), str) or result["result"] not in GATE_RESULTS:
                        errors.append(f"target_results[{index}].result must be a valid gate result")
                    for field in ("evidence_refs", "unmet_conditions"):
                        if field in result and not isinstance(result[field], list):
                            errors.append(f"target_results[{index}].{field} must be a list")
                if len(result_refs) != len(set(result_refs)):
                    errors.append("target_results must not contain duplicate target_ref values")
                validation_targets = document.get("validation_targets")
                if isinstance(validation_targets, list):
                    if any(not isinstance(target, str) for target in validation_targets):
                        errors.append("validation_targets must contain reference strings")
                    elif len(validation_targets) != len(set(validation_targets)):
                        errors.append("validation_targets must not contain duplicate references")
                    elif present_rule_bindings and result_refs != validation_targets:
                        errors.append("target_results must cover validation_targets exactly in order for a rule-bound gate")
                    elif not present_rule_bindings and set(result_refs) != set(validation_targets):
                        errors.append("target_results must cover validation_targets exactly")

            execution_summary = document.get("execution_summary")
            if not isinstance(execution_summary, dict):
                if "execution_summary" in document:
                    errors.append("execution_summary must be an object")
            else:
                missing_summary = sorted(EXECUTION_SUMMARY_FIELDS - execution_summary.keys())
                if missing_summary:
                    errors.append(
                        "execution_summary missing required fields: " + ", ".join(missing_summary)
                    )
                for field in EXECUTION_SUMMARY_FIELDS & execution_summary.keys():
                    value = execution_summary[field]
                    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                        errors.append(f"execution_summary.{field} must be a non-negative integer")

            next_responsibility = document.get("next_responsibility")
            if not isinstance(next_responsibility, str) or not next_responsibility.strip():
                errors.append("next_responsibility must be a non-empty string")
            _validate_passing_gate(document, errors, risk_check_at)

    if artifact_type == "validation-evidence" and document.get("status") == "Valid":
        if not isinstance(document.get("validity"), dict):
            errors.append("validity must be an object")
        for field in ("test_refs", "expected_sources", "observations", "raw_locators"):
            if not isinstance(document.get(field), list) or not document[field]:
                errors.append(f"Valid evidence requires a non-empty {field} list")
        observations = document.get("observations")
        if isinstance(observations, list):
            for index, item in enumerate(observations):
                if not (_non_empty_string(item) or isinstance(item, dict) and _has_observation_content(item)):
                    errors.append(f"observations[{index}] must contain non-empty text or structured observation content")
        locators = document.get("raw_locators")
        if isinstance(locators, list):
            for index, item in enumerate(locators):
                if not (_non_empty_string(item) or isinstance(item, dict) and _non_empty_string(item.get("locator"))):
                    errors.append(f"raw_locators[{index}] must be non-empty text or an object with a non-empty locator")
        if document.get("protocol_version") in {"DEV-SUITE-8.0", "DEV-SUITE-8.1"}:
            _bound_context(document, errors)
            run_ref = document.get("run_ref")
            if not _versioned_ref(run_ref, ("RUN",)):
                errors.append("Valid 8.x evidence requires a versioned run_ref")
            required_sources = [run_ref]
            for field, prefixes in (("test_refs", ("TC", "AUT", "TEST")), ("expected_sources", ())):
                refs = document.get(field)
                if isinstance(refs, list):
                    if any(not _versioned_ref(ref, prefixes) for ref in refs):
                        errors.append(f"Valid 8.x evidence requires versioned {field}")
                    required_sources.extend(refs)
            sources = document.get("sources")
            if not isinstance(sources, list) or any(ref not in sources for ref in required_sources):
                errors.append("Valid 8.x evidence sources must include run_ref, test_refs and expected_sources")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path, help="Path to a JSON artifact")
    args = parser.parse_args()
    try:
        document = load_json(args.artifact)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: unable to read artifact: {exc}", file=sys.stderr)
        return 2

    errors = validate_artifact(document)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(f"valid {document['type']} artifact: {document['id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
