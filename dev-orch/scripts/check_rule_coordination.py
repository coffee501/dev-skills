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
    steps = ("proposal", "binding", "merge", "propagation")
    if impacts == {"Unchanged"}:
        return ["reconcile"] if any(k in data for k in steps) else []
    return changed_gaps(data, steps, current)


if __name__ == "__main__":
    gaps = pending(json.load(sys.stdin))
    print(json.dumps({"pending": gaps}))
    sys.exit(1 if gaps else 0)
