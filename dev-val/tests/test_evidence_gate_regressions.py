from __future__ import annotations

import importlib.util
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EvidenceGateRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validator = load_script("validate_artifact")
        cls.normalizer = load_script("normalize_test_report")

    def gate(self):
        return {
            "protocol_version": "DEV-SUITE-8.1", "type": "validation-gate", "id": "GATE-1",
            "change": "CHG-1", "version": 1, "status": "Pass", "owner": "qa",
            "sources": ["VAL-1@v1", "RUN-1@v1", "EVD-1@v1"],
            "applies_to": {"target": "commit:abc", "environment": "local"},
            "risks": [], "evidence": ["EVD-1@v1"], "updated_at": "2026-10-11T10:00:00+08:00",
            "confirmation": "Suggested", "confirmation_record": None, "rule_version": "policy-v1",
            "validation_targets": ["VAL-1@v1"], "run_refs": ["RUN-1@v1"],
            "evidence_refs": ["EVD-1@v1"], "defect_refs": [],
            "target_results": [{"target_ref": "VAL-1@v1", "result": "Pass",
                                "evidence_refs": ["EVD-1@v1"], "unmet_conditions": []}],
            "execution_summary": {"selected": 1, "executed": 1, "passed": 1, "failed": 0,
                                  "blocked": 0, "skipped": 0, "not_run": 0},
            "missing_or_expired": [], "failures": [], "quarantined_or_skipped": [],
            "unverified_scope": [], "risk_acceptances": [], "reason": "current evidence satisfies policy",
            "invalidation_conditions": [], "revalidation_conditions": [],
            "next_responsibility": "dev-orch", "handoff_refs": [],
        }

    def evidence(self):
        return {
            "protocol_version": "DEV-SUITE-8.1", "type": "validation-evidence", "id": "EVD-1",
            "change": "CHG-1", "version": 1, "status": "Valid", "owner": "qa",
            "sources": ["RUN-1@v1", "TC-1@v1", "AC-1@v1"], "risks": [], "evidence": [],
            "applies_to": {"target": "commit:abc", "environment": "local"},
            "updated_at": "2026-10-11T10:00:00+08:00", "run_ref": "RUN-1@v1",
            "test_refs": ["TC-1@v1"], "expected_sources": ["AC-1@v1"],
            "observations": ["Passed"], "raw_locators": ["report.xml"], "validity": {},
        }

    def acceptance(self, issue):
        return {
            "accepted_by": "quality-owner", "authority": "AUTH-1@v1",
            "rule_version": "policy-v1",
            "scope": [issue], "reason": "approved substitute evidence meets policy",
            "tracking_ref": "RISK-1", "expires_at": "2026-10-12T00:00:00+08:00",
            "invalidation_conditions": ["candidate or environment changes"],
        }

    def test_pending_reuse_blocks_current_target_without_expiring_history(self):
        evidence = self.evidence()
        self.assertEqual(self.validator.validate_artifact(evidence), [])
        for review in ("PotentiallyAffected", "NeedsReview"):
            with self.subTest(review=review):
                self.assertTrue(self.validator.validate_artifact(dict(evidence, status=review)))
        for status in ("Expired", "Revoked"):
            self.assertEqual(self.validator.validate_artifact(dict(evidence, status=status)), [])

        gate = self.gate()
        gate.update(status="Blocked", unverified_scope=["VAL-1@v1"],
                    reason="Applicability of the earlier observation is unresolved")
        gate["target_results"][0].update(result="Blocked", unmet_conditions=["COND-1"])
        self.assertEqual(self.validator.validate_artifact(gate), [])
        self.assertTrue(self.validator.validate_artifact(dict(gate, status="Pass")))

    def test_pass_rejects_nonpassing_target_states(self):
        for state in ("Fail", "Blocked", "Expired", "NotAssessed"):
            with self.subTest(state=state):
                gate = self.gate()
                gate["target_results"][0]["result"] = state
                self.assertTrue(self.validator.validate_artifact(gate))
                gate["risk_acceptances"] = [self.acceptance("VAL-1@v1")]
                self.assertEqual(self.validator.validate_artifact(gate), [])
        for state in ({}, [], None):
            with self.subTest(malformed_state=state):
                gate = self.gate()
                gate["target_results"][0]["result"] = state
                self.assertTrue(self.validator.validate_artifact(gate))

    def test_pass_requires_resolved_conditions_or_scoped_acceptance(self):
        gate = self.gate()
        gate["target_results"][0]["unmet_conditions"] = ["COND-1"]
        self.assertTrue(self.validator.validate_artifact(gate))
        gate["risk_acceptances"] = [self.acceptance("COND-OTHER")]
        self.assertTrue(self.validator.validate_artifact(gate))
        gate["risk_acceptances"] = [self.acceptance("COND-1")]
        self.assertEqual(self.validator.validate_artifact(gate), [])
        gate["risk_acceptances"][0]["expires_at"] = "2026-10-10T00:00:00+08:00"
        self.assertTrue(self.validator.validate_artifact(gate))

    def test_model_scope_exclusion_does_not_waive_required_integration(self):
        gate = self.gate()
        gate["reason"] = "RUN-1@v1 covers the isolated model only"
        gate["risks"] = ["No conclusion about live external integration"]
        self.assertEqual(self.validator.validate_artifact(gate), [])
        gate["reason"] = "Integration required but unavailable"
        gate["unverified_scope"] = ["GAP-EXTERNAL-INTEGRATION"]
        gate["risk_acceptances"] = [self.acceptance("VAL-1@v1")]
        errors = self.validator.validate_artifact(gate)
        self.assertTrue(any("GAP-EXTERNAL-INTEGRATION" in error for error in errors), errors)

    def test_current_gate_gaps_require_scoped_risk_acceptance(self):
        for field in ("failures", "missing_or_expired", "quarantined_or_skipped", "unverified_scope"):
            with self.subTest(field=field):
                gate = self.gate()
                gate[field] = ["ISSUE-1"]
                self.assertTrue(self.validator.validate_artifact(gate))
                gate["risk_acceptances"] = [self.acceptance("ISSUE-1")]
                self.assertEqual(self.validator.validate_artifact(gate), [])
                gate["risk_acceptances"][0].pop("authority")
                self.assertTrue(self.validator.validate_artifact(gate))
        gate = self.gate()
        gate["failures"] = ["ISSUE-1"]
        gate["risk_acceptances"] = [self.acceptance("ISSUE-1")]
        gate["risk_acceptances"][0]["rule_version"] = "unrelated-policy"
        self.assertTrue(self.validator.validate_artifact(gate))

    def test_pass_requires_traceable_evidence_and_execution(self):
        for field in ("validation_targets", "run_refs", "evidence_refs"):
            with self.subTest(field=field):
                gate = self.gate()
                gate[field] = []
                self.assertTrue(self.validator.validate_artifact(gate))
        for refs in ([], ["EVD-unlisted@v1"], ["EVD-1"]):
            gate = self.gate()
            gate["target_results"][0]["evidence_refs"] = refs
            self.assertTrue(self.validator.validate_artifact(gate))
        gate = self.gate()
        gate["validation_targets"] = [{"id": "VAL-1"}]
        self.assertTrue(self.validator.validate_artifact(gate))

    def test_historical_failure_does_not_override_current_passing_targets(self):
        gate = self.gate()
        gate["execution_summary"].update(executed=2, failed=1)
        self.assertEqual(self.validator.validate_artifact(gate), [])

    def test_valid_evidence_requires_candidate_environment_and_versioned_sources(self):
        self.assertEqual(self.validator.validate_artifact(self.evidence()), [])
        for applies_to in ({}, {"target": "abc"}, {"environment": "local"},
                           {"target": " ", "environment": "local"},
                           {"target": {"version": ""}, "environment": "local"},
                           {"target": [""], "environment": "local"}):
            with self.subTest(applies_to=applies_to):
                evidence = self.evidence()
                evidence["applies_to"] = applies_to
                self.assertTrue(self.validator.validate_artifact(evidence))
        for field, value in (("run_ref", "RUN-1"), ("test_refs", ["TC-1"]),
                             ("expected_sources", ["AC-1"]), ("sources", ["RUN-1"]),
                             ("run_ref", "RUN-@v1"), ("test_refs", ["TC-1@sha256:"]),
                             ("run_ref", "RUN-1@v")):
            with self.subTest(field=field):
                evidence = self.evidence()
                evidence[field] = value
                self.assertTrue(self.validator.validate_artifact(evidence))
        evidence = self.evidence()
        evidence["test_refs"] = ["TEST-local@v1"]
        evidence["sources"] = ["RUN-1@v1", "TEST-local@v1", "AC-1@v1"]
        self.assertEqual(self.validator.validate_artifact(evidence), [])
        for field in ("candidate_version", "contract_version", "code_version", "build_version"):
            evidence = self.evidence()
            evidence["applies_to"] = {field: "abc", "environment": "local"}
            self.assertEqual(self.validator.validate_artifact(evidence), [])
        evidence = self.evidence()
        evidence["applies_to"]["target"] = {"locator": "build://candidate", "version": "abc"}
        self.assertEqual(self.validator.validate_artifact(evidence), [])

    def test_legacy_evidence_preserves_minimum_contract(self):
        evidence = self.evidence()
        evidence.update(protocol_version="DEV-SUITE-7.1", applies_to={}, run_ref="RUN-1",
                        sources=["RUN-1"], test_refs=["TC-1"], expected_sources=["AC-1"])
        self.assertEqual(self.validator.validate_artifact(evidence), [])

    def test_valid_evidence_rejects_empty_observations_and_raw_locators(self):
        invalid = (None, "", " ", {}, [], {"value": None}, {"value": [None]})
        for field in ("observations", "raw_locators"):
            for value in invalid:
                with self.subTest(field=field, value=value):
                    evidence = self.evidence()
                    evidence[field] = [value]
                    errors = self.validator.validate_artifact(evidence)
                    self.assertTrue(any(field in error for error in errors), errors)
        for locator in ({"description": "report"}, {"locator": " "}):
            evidence = self.evidence()
            evidence["raw_locators"] = [locator]
            self.assertTrue(self.validator.validate_artifact(evidence))

    def test_valid_evidence_accepts_structured_observations_and_locators(self):
        evidence = self.evidence()
        evidence["observations"] = [{"result": "Passed"}, {"value": 0}, {"value": False}]
        evidence["raw_locators"] = [{"locator": "report.xml", "testcase": "retry"}]
        self.assertEqual(self.validator.validate_artifact(evidence), [])

    def test_explicit_empty_results_and_annotations(self):
        evidence = self.evidence()
        for value in (None, [], "", {}, 0, False):
            evidence["observations"] = [{"actual": value}]
            self.assertEqual(self.validator.validate_artifact(evidence), [])
        for annotation in ({"note": "ok"}, {"notes": "ok", "expected": 3}, {"actual": " "}):
            evidence["observations"] = [annotation]
            self.assertTrue(self.validator.validate_artifact(evidence))

    def test_run_distinguishes_manual_execution_from_no_attempt(self):
        run = {key: value for key, value in self.evidence().items()
               if key in self.validator.COMMON_FIELDS or key in {"test_refs", "applies_to"}}
        run["sources"] = ["TC-1@v1"]
        run.update(type="validation-run", id="RUN-1", commands=[], objective="inspect",
                   attempts=[], cleanup={}, status="Planned")
        self.assertEqual(self.validator.validate_artifact(run), [])
        for status in ("Passed", "Failed"):
            run["status"] = status
            for attempts in ([], None, "ok", [{}], [{"note": "ok"}], [" "], [{"command": "check"}]):
                run["attempts"] = attempts
                self.assertTrue(self.validator.validate_artifact(run), attempts)
            run["attempts"] = [{"step": "inspect result", "result": status}]
            self.assertEqual(self.validator.validate_artifact(run), [])
        run.update(status="Passed", commands=["check"], attempts=[{"exit_code": 0}])
        self.assertEqual(self.validator.validate_artifact(run), [])

    def test_pass_needs_an_executed_attempt_and_confirmation_needs_scope(self):
        run = dict(self.evidence(), type="validation-run", id="RUN-1", status="Passed",
                   objective="check", commands=[], cleanup={})
        run["attempts"] = [{"status": "Skipped"}, {"result": "NotRun"}]
        self.assertTrue(self.validator.validate_artifact(run))
        run["attempts"].append({"result": "Passed", "observation": "matched"})
        self.assertEqual(self.validator.validate_artifact(run), [])
        gate = self.gate()
        for scope in ([" "], {"x": ""}, {"targets": [None]}, ["VAL-1@v1"]):
            with self.subTest(scope=scope):
                gate.update(confirmation="Confirmed", confirmation_record={
                    "confirmed_by": "qa", "confirmed_at": gate["updated_at"],
                    "basis": ["EVD-1@v1"], "scope": scope,
                })
                self.assertEqual(not self.validator.validate_artifact(gate), scope == ["VAL-1@v1"])

    def normalize_xml(self, xml):
        with patch.object(self.normalizer.ET, "parse", return_value=ET.ElementTree(ET.fromstring(xml))):
            return self.normalizer.normalize_junit(Path("memory.xml"), "RUN-1")

    def test_junit_counts_describe_completeness_not_individual_results(self):
        for tag in ("testsuites", "testsuite"):
            body = '<testcase name="a"/>'
            if tag == "testsuites":
                body = f"<testsuite>{body}</testsuite>"
            for counts in ('tests="2"', 'failures="1"', 'errors="1"', 'tests="?"'):
                report = self.normalize_xml(f"<{tag} {counts}>{body}</{tag}>")
                self.assertTrue(report["count_discrepancies"])
                self.assertEqual(report["totals"]["passed"], 1)
        for count in (1, 2):
            report = self.normalize_xml(f'''<testsuite tests="{count}">
              <testcase name="a"/><testsuite tests="1" failures="1">
              <testcase name="b"><failure/></testcase></testsuite></testsuite>''')
            self.assertFalse(report.get("count_discrepancies"))
            self.assertEqual(report["totals"]["tests"], 2)

    def test_junit_non_execution_and_conflicting_signals(self):
        report = self.normalize_xml('''<testsuite>
          <testcase status="notrun" result="suppressed"/>
          <testcase status="disabled"/>
          <testcase status="run" result="completed"/>
          <testcase status="notrun"><failure/></testcase>
          <testcase status="failed"/>
        </testsuite>''')
        self.assertEqual([case["status"] for case in report["cases"]],
                         ["NotRun", "Skipped", "Passed", "Failed", "Blocked"])
        self.assertEqual(report["totals"]["not_run"], 1)
        self.assertTrue(report["cases"][3]["result_conflict"])

    def test_junit_namespaces_preserve_nested_results_and_locations(self):
        report = self.normalize_xml('''<testsuites xmlns="urn:report"><testsuite name="outer">
          <testcase name="one"><skipped/></testcase>
          <testsuite name="inner"><testcase name="two"><failure>broken</failure></testcase>
          <testcase name="three"><flakyError>retry</flakyError></testcase></testsuite>
        </testsuite></testsuites>''')
        self.assertEqual([c["status"] for c in report["cases"]], ["Skipped", "Failed", "Passed"])
        self.assertEqual(report["totals"]["flaky"], 1)
        self.assertEqual(report["cases"][1]["source_locator"], "memory.xml#suite=2&case=1")

    def test_junit_unrecognized_input_is_not_an_empty_run(self):
        wrapped = self.normalize_xml('''<report><j:testsuite xmlns:j="urn:junit">
          <j:testcase name="failed"><j:error/></j:testcase></j:testsuite></report>''')
        self.assertEqual(wrapped["totals"]["failed"], 1)
        with self.assertRaises(ValueError):
            self.normalize_xml("<report><case result='failed'/></report>")
        empty = self.normalize_xml("<testsuite/>")
        self.assertEqual(empty["totals"]["tests"], 0)
        self.assertIn("No test cases", " ".join(empty["limitations"]))

    def test_junit_flaky_success_preserves_first_failure_and_retry_metadata(self):
        for kind in ("flakyFailure", "flakyError"):
            with self.subTest(kind=kind):
                report = self.normalize_xml(f'''<testsuite name="s"><testcase name="flaky">
                  <{kind} message="first fail"><stackTrace>trace-first</stackTrace></{kind}>
                </testcase></testsuite>''')
                case = report["cases"][0]
                self.assertEqual(case["status"], "Passed")
                self.assertTrue(case["flaky"])
                self.assertEqual(case["failure_history"][0]["kind"], kind)
                self.assertIn("first fail", case["failure_history"][0]["detail"])
                self.assertIn("trace-first", case["failure_history"][0]["detail"])
                self.assertIn("memory.xml", case["source_locator"])
                self.assertEqual(report["totals"]["failed"], 0)

    def test_junit_failed_reruns_preserve_original_and_subsequent_failures(self):
        for kind in ("rerunFailure", "rerunError"):
            with self.subTest(kind=kind):
                report = self.normalize_xml(f'''<testsuite name="s"><testcase name="failed">
                  <failure message="first fail">first trace</failure>
                  <{kind} message="retry fail">retry trace</{kind}>
                </testcase></testsuite>''')
                case = report["cases"][0]
                self.assertEqual(case["status"], "Failed")
                self.assertEqual([entry["kind"] for entry in case["failure_history"]], ["failure", kind])
                self.assertIn("first fail", case["failure_history"][0]["detail"])
                self.assertIn("retry fail", case["failure_history"][1]["detail"])
                self.assertEqual(report["totals"]["failed"], 1)

    def test_junit_standalone_failed_rerun_is_not_a_clean_pass(self):
        report = self.normalize_xml('''<testsuite name="s"><testcase name="failed">
          <rerunFailure message="retry failed"/>
        </testcase></testsuite>''')
        self.assertEqual(report["cases"][0]["status"], "Failed")

    def test_junit_unknown_retry_extension_is_disclosed(self):
        report = self.normalize_xml('''<testsuite name="s"><testcase name="unknown">
          <retryFailure message="unknown retry format"/>
        </testcase></testsuite>''')
        self.assertEqual(report["cases"][0]["status"], "Blocked")
        self.assertTrue(any("retryFailure" in item for item in report["limitations"]))

    def test_junit_bounded_failure_history_retains_truncation_and_source(self):
        root = ET.fromstring('''<testsuite name="s"><testcase name="flaky">
          <flakyFailure message="long first failure"><stackTrace>full original trace</stackTrace></flakyFailure>
        </testcase></testsuite>''')
        with patch.object(self.normalizer.ET, "parse", return_value=ET.ElementTree(root)):
            report = self.normalizer.normalize_junit(Path("memory.xml"), "RUN-1", detail_limit=8)
        case = report["cases"][0]
        self.assertEqual(len(case["failure_history"][0]["detail"]), 8)
        self.assertTrue(case["failure_history"][0]["detail_truncated"])
        self.assertEqual(case["source_locator"], "memory.xml#suite=1&case=1")

    def test_shortened_case_details_are_identifiable_without_retry_history(self):
        for kind in ("failure", "error", "skipped"):
            for limit in (0, 3, 4):
                with self.subTest(kind=kind, limit=limit):
                    root = ET.fromstring(f'<testsuite><testcase><{kind} message="未保留值"/></testcase></testsuite>')
                    with patch.object(self.normalizer.ET, "parse", return_value=ET.ElementTree(root)):
                        report = self.normalizer.normalize_junit(Path("sample.xml"), "RUN-1", detail_limit=limit)
                    case = report["cases"][0]
                    self.assertEqual(case["detail"], "未保留值"[:limit])
                    self.assertEqual(case.get("detail_truncated", False), limit < 4)
                    self.assertEqual(case["source_locator"], "sample.xml#suite=1&case=1")

    def test_junit_standard_results_keep_existing_meaning(self):
        report = self.normalize_xml('''<testsuite name="s"><testcase name="pass"/>
          <testcase name="fail"><failure message="failed"/></testcase>
          <testcase name="error"><error message="error"/></testcase>
          <testcase name="skip"><skipped message="disabled"/></testcase></testsuite>''')
        self.assertEqual([case["status"] for case in report["cases"]], ["Passed", "Failed", "Failed", "Skipped"])
        self.assertEqual((report["totals"]["passed"], report["totals"]["failed"], report["totals"]["skipped"]), (1, 2, 1))

    def test_nested_suites_preserve_every_case_once(self):
        xml = """<testsuites><testsuite name="outer">
          <testcase name="outer-pass"/>
          <testsuite name="inner"><testcase name="inner-fail"><failure message="boom"/></testcase>
            <testsuite name="deep"><testcase name="deep-skip"><skipped/></testcase></testsuite>
          </testsuite></testsuite><testsuite name="sibling"><testcase name="sibling-error"><error/></testcase></testsuite>
        </testsuites>"""
        for root in (ET.fromstring(xml), ET.fromstring(xml).find("testsuite")):
            with self.subTest(root=root.tag):
                with patch.object(self.normalizer.ET, "parse", return_value=ET.ElementTree(root)):
                    report = self.normalizer.normalize_junit(Path("memory.xml"), "RUN-1")
                names = [case["name"] for case in report["cases"]]
                self.assertEqual(len(names), 4 if root.tag == "testsuites" else 3)
                self.assertEqual(len(names), len(set(names)))
                self.assertEqual(report["totals"]["failed"], 2 if root.tag == "testsuites" else 1)
                self.assertEqual(report["totals"]["skipped"], 1)


if __name__ == "__main__":
    unittest.main()
