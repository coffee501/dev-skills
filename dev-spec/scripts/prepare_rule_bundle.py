"""Prepare a new rule-bound evidence bundle without changing original run records."""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from validate_rule_impact import DOWNSTREAM_REF, validate_impact
from validate_rule_increment import validate, validate_increment
from validate_rule_merge import _increment_ref, _version_ref


def require(condition, message):
    if not condition:
        raise ValueError(message)


def bind(doc, key, expected):
    require(key not in doc or doc[key] == expected, f"conflicting {key}")
    doc[key] = expected


def ready_increment(inc):
    """Timestamp a new candidate after confirmation without modifying its scope."""
    require(inc.get("status") in ("Draft", "ReadyForMerge"), "expected a new rule change")
    require("candidate" in inc and inc.get("work_kind") != "baseline", "need a change candidate")
    ready = dict(inc, status="ReadyForMerge", updated_at=datetime.now(timezone.utc).isoformat())
    errors = validate_increment(ready)
    require(not errors, "; ".join(errors))
    return ready


def git_context(inc, paths):
    """Check the tracked inputs in the working repository before running tests."""
    errors = validate_increment(inc)
    require(not errors, "; ".join(errors))
    require(inc["status"] == "ReadyForMerge" and "candidate" in inc, "need a ready candidate")
    require(paths, "specify tracked inputs with --path")
    # Leave stderr attached for diagnostics. Only stdout carries the object ID.
    head = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], stdout=subprocess.PIPE,
                          text=True, check=True).stdout.strip()
    require(head == inc["candidate"]["version"], "HEAD does not match candidate")
    subprocess.run(["git", "--literal-pathspecs", "ls-files", "--error-unmatch", "--", *paths],
                   stdout=subprocess.DEVNULL, check=True)
    result = subprocess.run(["git", "--literal-pathspecs", "diff", "--quiet", "--exit-code",
                             "--no-ext-diff", head, "--", *paths])
    require(result.returncode != 1, "tracked inputs differ from candidate")
    result.check_returncode()
    return dict(candidate=inc["candidate"], target=inc["applies_to"]["target"],
                environment=inc["applies_to"]["environment"])


def prepare(inc, draft):
    errors = validate_increment(inc)
    require(not errors, "; ".join(errors))
    require(inc["status"] == "ReadyForMerge" and "candidate" in inc, "need a ready change")
    gate, impact = draft["gate"], draft["impact"]
    plan = draft["plan"]
    for key in ("basis", "excluded", "required", "unverified"):
        require(isinstance(plan[key], list) and all(isinstance(x, str) and x.strip()
                for x in plan[key]), f"invalid plan.{key}")
    require(plan["basis"] and plan["required"], "missing scope basis or targets")
    require(not set(plan["excluded"]).intersection(plan["required"] + plan["unverified"]),
            "excluded scope overlaps a required target or gap")
    bind(gate, "validation_targets", plan["required"])
    bind(gate, "unverified_scope", plan["unverified"])
    bind(gate, "rule_increment_ref", _increment_ref(inc))
    bind(gate, "rule_entry_scope", inc["entry_scope"])
    for key in ("base", "candidate"):
        bind(gate, key, inc[key])
    require(isinstance(gate["reason"], str) and gate["reason"].strip(), "missing gate reason")
    gate["reason"] += " / 验证依据 " + "、".join(plan["basis"])
    if plan["excluded"]:
        gate["reason"] += " / 范围外 " + "、".join(plan["excluded"])
    require(draft["evidence"], "missing evidence")
    files = {}
    for index, ev in enumerate(draft["evidence"], 1):
        run = draft["runs"][ev["run_ref"]]
        require(run["candidate"] == inc["candidate"], "run candidate mismatch")
        scope = ev.setdefault("applies_to", {})
        for field in ("target", "environment"):
            require(run[field] == inc["applies_to"][field], f"run {field} mismatch")
            bind(scope, field, run[field])
        bind(scope, "candidate_version", run["candidate"]["version"])
        require(isinstance(ev["observations"], list), "observations must be a list")
        ev["observations"] = [x for x in ev["observations"] if not isinstance(x, str) or x.strip()]
        ev["sources"] = list(dict.fromkeys([*ev.get("sources", []), ev["run_ref"],
                                           *ev["test_refs"], *ev["expected_sources"]]))
        files[f"evidence-{index}.json"] = ev

    bind(impact, "sources", [_increment_ref(inc)])
    bind(impact, "inputs", [item["rule_id"] + "@" + _version_ref(item["version"])
                            for item in inc["entry_scope"]])
    require("impact_assessment" in impact, "supply impact_assessment with status, scope and basis")
    if "downstream_refs" in draft:
        refs = draft["downstream_refs"]
        require(isinstance(refs, list) and all(isinstance(x, str) and DOWNSTREAM_REF.fullmatch(x)
                                               for x in refs), "downstream_refs requires artifact IDs")
        bind(impact, "invalidated", refs)
    elif impact["impact_assessment"]["status"] in ("Unknown", "NoKnownImpact"):
        impact.setdefault("invalidated", [])
    errors = validate_impact(impact, _increment_ref(inc))
    require(not errors, "; ".join(errors))
    with TemporaryDirectory() as tmp:
        paths = []
        for name, ev in files.items():
            path = Path(tmp) / name
            path.write_text(json.dumps(ev), encoding="utf-8")
            paths.append(path)
        errors = validate(inc, gate, paths)
        require(not errors, "; ".join(errors))
    return {**files, "gate.json": gate, "impact.json": impact}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("increment", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--ready", action="store_true", help="create a ready increment from a confirmed draft")
    modes.add_argument("--run-context", action="store_true", help="check Git inputs and export RUN identity")
    parser.add_argument("--path", action="append", help="tracked input path, repeat for each input")
    parser.add_argument("draft", type=Path, nargs="?")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        inc = json.loads(args.increment.read_text(encoding="utf-8-sig"))
        require(not args.path or args.run_context, "--path requires --run-context")
        if args.ready or args.run_context:
            require(args.draft is None, "expected only input and output paths")
            doc = git_context(inc, args.path) if args.run_context else ready_increment(inc)
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(doc, stream, ensure_ascii=False, indent=2)
            print("Verified RUN identity." if args.run_context else "Validated ReadyForMerge increment. Gate still required.")
            return 0
        require(args.draft is not None, "missing bundle draft")
        docs = prepare(inc, json.loads(args.draft.read_text(encoding="utf-8-sig")))
        args.output.mkdir()
        for name, doc in docs.items():
            (args.output / name).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    except (KeyError, TypeError, ValueError, AttributeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("Validated evidence, gate and proposed impact. Merge and archive still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
