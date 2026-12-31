"""Check evidence references for a full development handoff, never authorize a merge."""
import importlib.util
import json
from pathlib import Path
import sys


def load_rules():
    path = Path(__file__).resolve().parents[2] / "dev-spec/scripts/validate_rule_increment.py"
    spec = importlib.util.spec_from_file_location("rule_increment", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = load_rules()
PLACEHOLDERS = {"", "-", "unknown", "tbd", "todo", "n/a", "none", "null", "未知", "待定", "待确认"}


def present(value):
    return isinstance(value, str) and value.strip().casefold() not in PLACEHOLDERS


def disabled(data):
    policy = data["disabled_by"]
    return (set(data) == {"project", "scope", "disabled_by"}
            and isinstance(policy, dict)
            and all(present(policy.get(k)) for k in ("project", "scope", "source", "version"))
            and all(policy[k] == data[k] for k in ("project", "scope")))


def changed_gaps(data, steps, current):
    gaps = [step for step in steps if not current(data.get(step))]
    if gaps:
        return gaps

    proposal = data["proposal"]
    base, entries = proposal.get("base"), proposal.get("entry_scope")
    if not rules.valid_rule_scope(base, entries):
        return ["proposal"]
    ref = data["binding"].get("rule_increment_ref")
    if not isinstance(ref, str) or not rules.VERSIONED_REF.fullmatch(ref):
        return ["binding"]
    for step in ("binding", "merge"):
        item = data[step]
        if (item.get("rule_increment_ref") != ref or item["basis"] != ref
                or item.get("base") != base or item.get("entry_scope") != entries
                or not rules.valid_rule_scope(item.get("base"), item.get("entry_scope"))):
            gaps.append(step)
    sources = data["propagation"].get("sources")
    if not isinstance(sources, list) or ref not in sources:
        gaps.append("propagation")
    return gaps


def resolved(row, record):
    resolution = row.get("resolution")
    if not (isinstance(resolution, dict) and present(resolution.get("basis"))
            and present(row.get("basis")) and present(row.get("behavior"))
            and all(present(record.get(k)) and resolution.get(k) == record[k]
                    for k in ("candidate", "scope"))):
        return False
    if resolution.get("fact_kind") == "observation":
        # Recording an unrelated behavior closes only the documentation gap.
        return (row.get("existing_rule_assessment") == "Missing" and row.get("rule") is None
                and row.get("affects_current") is False and "follow_up" not in row)
    return (row.get("existing_rule_assessment") == "Drifted" and present(row.get("rule"))
            and row.get("affects_current") is True and "fact_kind" not in resolution)


def follow_ups(record):
    return [row for row in record["checks"] if isinstance(row, dict)
            and row.get("existing_rule_assessment") != "Aligned" and not resolved(row, record)]


def reconciled(record):
    """Compare independently collected inventories, including paths with no rule."""
    catalog, behaviors, checks = (record.get(k) for k in ("rules", "behaviors", "checks"))
    for items in (catalog, behaviors):
        if not isinstance(items, list) or not all(map(present, items)) or len(items) != len(set(items)):
            return False
    if not isinstance(checks, list):
        return False
    if not catalog and not behaviors:
        return not checks and present(record.get("not_applicable"))
    if "not_applicable" in record:
        return False
    matched_rules, matched_behaviors = set(), set()
    path_status = {}
    for row in checks:
        if not isinstance(row, dict) or not present(row.get("basis")):
            return False
        rule, behavior = row.get("rule"), row.get("behavior")
        status = row.get("existing_rule_assessment")
        if rule is not None:
            if not present(rule):
                return False
            matched_rules.add(rule)
        if behavior is not None:
            if not present(behavior):
                return False
            matched_behaviors.add(behavior)
        if not (rule or behavior):
            return False
        if behavior and path_status.setdefault(behavior, status == "Missing") != (status == "Missing"):
            return False
        if status in ("Aligned", "Drifted") and not (rule and behavior):
            return False
        if status == "Aligned" or resolved(row, record):
            continue
        if status == "Missing" and rule is not None:
            return False
        if status == "Obsolete" and rule is None:
            return False
        if status not in ("Missing", "Drifted", "Obsolete", "Unknown"):
            return False
        if row.get("affects_current") is not False or not all(
                present(row.get(k)) for k in ("owner", "follow_up")):
            return False
    return matched_rules == set(catalog) and matched_behaviors == set(behaviors)


def pending(data):
    if not isinstance(data, dict):
        return ["context"]
    if "disabled_by" in data:
        return [] if disabled(data) else ["policy"]
    keys = ("candidate", "scope")
    if not all(present(data.get(k)) for k in keys):
        return ["context"]

    def current(item):
        return (isinstance(item, dict) and present(item.get("basis"))
                and all(item.get(k) == data[k] for k in keys))

    assessments = data.get("assessments")
    if not isinstance(assessments, dict):
        return ["assessments"]
    roles = ("dev-req", "dev-impl", "dev-cr")
    gaps = [r for r in roles if not current(assessments.get(r))
            or assessments[r].get("impact") not in ("Changed", "Unchanged")]
    if gaps:
        return gaps
    impacts = {assessments[r]["impact"] for r in roles}
    if len(impacts) > 1:
        return list(roles)
    record = data.get("reconciliation")
    gaps = [] if current(record) and reconciled(record) else ["reconciliation"]
    steps = ("proposal", "binding", "merge", "propagation")
    if impacts == {"Unchanged"}:
        return gaps + (["reconcile"] if any(k in data for k in steps) else [])
    return gaps + changed_gaps(data, steps, current)


if __name__ == "__main__":
    data = json.load(sys.stdin)
    gaps = pending(data)
    result = {"pending": gaps}
    record = data.get("reconciliation") if isinstance(data, dict) else None
    if isinstance(record, dict) and isinstance(record.get("checks"), list):
        result["follow_ups"] = follow_ups(record)
    print(json.dumps(result))
    sys.exit(1 if gaps else 0)
