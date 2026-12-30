#!/usr/bin/env python3
"""Normalize JUnit XML into a neutral dev-val JSON result summary."""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any


RETRY_ELEMENTS = {"flakyFailure", "flakyError", "rerunFailure", "rerunError"}
RESULT_ELEMENTS = {"failure", "error", "skipped"} | RETRY_ELEMENTS


def _detail(node: ET.Element, limit: int) -> dict[str, Any]:
    body = "".join(node.itertext())
    value = (node.get("message") or "") + ("\n" + body if body else "")
    value = value.strip()
    return {"detail": value[:limit] if value else None, "detail_truncated": len(value) > limit}


def _case_result(case: ET.Element, limit: int) -> dict[str, Any]:
    signals = {case.get(key, "").strip().lower() for key in ("status", "result")}
    not_run = signals & {"notrun", "not_run", "not-run", "not run", "suppressed"}
    disabled = signals & {"disabled", "skipped", "ignored"}
    negative = signals & {"error", "failed", "failure", "aborted", "blocked", "timeout", "cancelled", "canceled"}
    failure = case.find("failure")
    error = case.find("error")
    skipped = case.find("skipped")
    retry_nodes = [node for node in case if node.tag in RETRY_ELEMENTS]
    unsupported = [node for node in case if node.tag not in RESULT_ELEMENTS
                   and any(token in node.tag.lower() for token in ("retry", "rerun", "flaky", "failure", "error"))]
    rerun = next((node for node in retry_nodes if node.tag.startswith("rerun")), None)
    if failure is not None or error is not None:
        status = "Failed"
        detail = _detail(failure if failure is not None else error, limit)
    elif rerun is not None:
        status = "Failed"
        detail = _detail(rerun, limit)
    elif negative:
        status = "Blocked"
        detail = {"detail": "Unresolved result attribute; inspect the source report."}
    elif skipped is not None or disabled or not_run:
        status = "NotRun" if not_run and skipped is None else "Skipped"
        detail = _detail(skipped, limit) if skipped is not None else {"detail": None}
    elif unsupported:
        status = "Blocked"
        detail = {"detail": "Unsupported result extension; inspect the source report."}
    else:
        status = "Passed"
        detail = {"detail": None}
    result = {
        "id": case.get("id"),
        "classname": case.get("classname"),
        "name": case.get("name") or "unnamed-test",
        "duration_seconds": float(case.get("time", "0") or 0),
        "status": status,
        **detail,
    }
    inactive = not_run or disabled or skipped is not None
    failed_attempt = status == "Failed" or retry_nodes or negative
    positive_conflict = "passed" in signals and status != "Passed"
    if (inactive and failed_attempt) or positive_conflict:
        result["result_conflict"] = True
    if not_run or disabled or negative or positive_conflict:
        result["source_result"] = {key: case.get(key) for key in ("status", "result") if key in case.attrib}
    if retry_nodes or unsupported:
        result["flaky"] = status == "Passed" and any(node.tag.startswith("flaky") for node in retry_nodes)
        result["failure_history"] = [
            {"kind": node.tag, **_detail(node, limit)}
            for node in case if node.tag in RESULT_ELEMENTS - {"skipped"} or node in unsupported
        ]
    if unsupported:
        result["unsupported_result_elements"] = [node.tag for node in unsupported]
    return result


def _count_discrepancies(root: ET.Element, direct: dict[ET.Element, Counter]) -> list[dict[str, Any]]:
    # Parent suites may report either their own cases or the entire subtree.
    totals = {}
    issues = []
    for node in reversed(list(root.iter())):
        if node.tag.rpartition("}")[2] not in {"testsuite", "testsuites"}:
            continue
        own = direct.get(node, Counter())
        total = own.copy()
        for child in node:
            if child in totals:
                total.update(totals[child])
        totals[node] = total
        declared = {key: node.get(key).strip() for key in ("tests", "failures", "errors", "skipped")
                    if key in node.attrib}
        if not declared:
            continue
        options = [total, own] if node in direct and own["tests"] else [total]
        try:
            expected = {key: int(value) for key, value in declared.items()}
        except ValueError:
            expected = None
        if not any(expected == {key: counts[key] for key in declared} for counts in options):
            issues.append({"suite": node.get("name"), "declared": declared,
                           "parsed": [{key: counts[key] for key in declared} for counts in options]})
    return issues


def normalize_junit(path: Path, run_id: str, detail_limit: int = 4000) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    suites = list(root.iterfind(".//{*}testsuite"))
    if root.tag.rpartition("}")[2] == "testsuite":
        suites.insert(0, root)
    if not suites and root.tag.rpartition("}")[2] != "testsuites":
        raise ValueError("no JUnit testsuite found")

    cases: list[dict[str, Any]] = []
    suite_names: list[str] = []
    direct = {}
    for suite_index, suite in enumerate(suites, 1):
        counts = direct[suite] = Counter()
        suite_names.append(suite.get("name") or "unnamed-suite")
        for case_index, case in enumerate(suite.findall("{*}testcase"), 1):
            # Strip the case namespace only, leaving unrelated vendor extensions distinct.
            namespace, _, _ = case.tag.rpartition("}")
            if namespace:
                for node in case:
                    node.tag = node.tag.removeprefix(namespace + "}")
            result = _case_result(case, detail_limit)
            counts["tests"] += 1
            if result["status"] == "Failed":
                is_error = case.find("error") is not None or case.find("rerunError") is not None
                counts["errors" if is_error else "failures"] += 1
            elif result["status"] == "Skipped":
                counts["skipped"] += 1
            result["source_locator"] = f"{path}#suite={suite_index}&case={case_index}"
            cases.append(result)

    discrepancies = _count_discrepancies(root, direct)
    limitations = []
    if discrepancies:
        limitations.append("Declared suite counts disagree with parsed cases; verify report completeness.")
    if any(case.get("result_conflict") for case in cases):
        limitations.append("Conflicting execution signals; inspect the original results.")
    if any(case["status"] == "Blocked" for case in cases):
        limitations.append("Unresolved case outcomes require source review.")
    totals = {
        "tests": len(cases),
        "passed": sum(case["status"] == "Passed" for case in cases),
        "failed": sum(case["status"] == "Failed" for case in cases),
        "skipped": sum(case["status"] == "Skipped" for case in cases),
        "not_run": sum(case["status"] == "NotRun" for case in cases),
        "blocked": sum(case["status"] == "Blocked" for case in cases),
        "flaky": sum(case.get("flaky", False) for case in cases),
        "duration_seconds": round(sum(case["duration_seconds"] for case in cases), 6),
    }
    return {
        "schema_version": 1,
        "format": "dev-val-normalized-test-report",
        "source_format": "junit-xml",
        "run_ref": run_id,
        "source": str(path),
        "suites": suite_names,
        "totals": totals,
        "cases": cases,
        "count_discrepancies": discrepancies,
        "limitations": [
            *limitations,
            *([] if cases else ["No test cases collected; verify report format and test selection."]),
            "This normalized report is derived evidence and does not replace the source report.",
            "Version, environment, expected-source and authorization context must be recorded in RUN/EVD.",
            "Review output for secrets or sensitive data before retention or sharing.",
            "Failure details are bounded by detail_limit; source_locator identifies the full original record.",
            *[f"Unsupported result extension {tag}; inspect the source report before using this case as passing evidence."
              for tag in sorted({tag for case in cases for tag in case.get("unsupported_result_elements", [])})],
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="JUnit XML report")
    parser.add_argument("--run-id", required=True, help="Source RUN identifier")
    parser.add_argument("--output", type=Path, help="Write JSON to this path; otherwise stdout")
    parser.add_argument("--detail-limit", type=int, default=4000)
    args = parser.parse_args()
    if args.detail_limit < 0:
        parser.error("--detail-limit must be non-negative")
    try:
        document = normalize_junit(args.report, args.run_id, args.detail_limit)
    except (OSError, ET.ParseError, ValueError) as exc:
        print(f"ERROR: unable to normalize report: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
