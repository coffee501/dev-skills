from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / "tests" / ".fixtures-evidence"


def load_validator():
    path = ROOT / "scripts" / "validate_rule_increment.py"
    spec = importlib.util.spec_from_file_location("rule_increment_validator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RuleIncrementBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validator = load_validator()

    def test_increment_preserves_approval_and_traceability_under_reordering(self) -> None:
        increment = json.loads((ROOT / "tests/examples/increment.json").read_text(encoding="utf8"))
        self.assertEqual([], self.validator.validate_increment(increment))
        increment["sources"].reverse()
        increment["confirmation"]["scope"].reverse()
        self.assertEqual([], self.validator.validate_increment(increment))
        self.assertTrue(self.validator.validate(increment, None))
        increment["confirmation"]["status"] = "Pending"
        self.assertTrue(self.validator.validate_increment(increment))

    def test_increment_rejects_unbound_requirement_version(self) -> None:
        increment = json.loads((ROOT / "tests/examples/increment.json").read_text(encoding="utf8"))
        self.assertEqual([], self.validator.validate_increment(increment))
        rule_sources = increment["confirmation"]["rule_sources"]
        next(iter(rule_sources.values()))[0] = "REQ-999@v99"
        self.assertTrue(self.validator.validate_increment(increment))

    def increment(self):
        return {
            "protocol_version": "DEV-SUITE-8.1",
            "id": "RULEINC-001",
            "type": "rule-increment",
            "change": "CHG-001",
            "version": 1,
            "status": "ReadyForMerge",
            "owner": "spec-owner",
            "base": {"repository": "example/project", "commit": "a" * 40, "rule_library_version": "rules-v3"},
            "candidate": {"id": "build-001", "version": "candidate-v1"},
            "entry_scope": [{"rule_id": "RULE-017", "version": 2, "operation": "modify"}],
            "confirmation": {
                "status": "Confirmed", "confirmed_by": "business-owner",
                "confirmed_at": "2026-01-01T00:00:00+08:00",
                "scope": ["RULE-017", "AC-031"],
                "rule_sources": {"RULE-017@v2": ["REQ-001@v1"]}, "basis": ["CONF-001@v1"],
            },
            "archive_identity": {"id": "ARCH-001", "version": 1},
            "sources": ["REQ-001@v1", "RULE-017@v2", "AC-031@v2"],
            "applies_to": {"target": "candidate-v1", "environment": "test"},
            "evidence": [], "risks": [],
            "updated_at": "2026-01-01T00:00:00+08:00",
        }

    def gate(self):
        return {
            "protocol_version": "DEV-SUITE-8.1", "id": "GATE-001",
            "type": "validation-gate", "change": "CHG-001", "version": 1,
            "status": "Pass", "confirmation": "Suggested",
            "owner": "validation-owner",
            "rule_version": "gate-policy-v1",
            "applies_to": {"target": "candidate-v1", "environment": "test"},
            "confirmation_record": None,
            "sources": ["VAL-001@v1", "RUN-001@v1", "EVD-001@v1"],
            "rule_increment_ref": "RULEINC-001@v1",
            "candidate": {"id": "build-001", "version": "candidate-v1"},
            "base": {"repository": "example/project", "commit": "a" * 40, "rule_library_version": "rules-v3"},
            "rule_coverage": [dict(rule_ref="RULE-017@v2", ac_ref="AC-031@v2",
                                   test_ref="TC-001@v1", target_ref="VAL-001@v1")],
            "rule_entry_scope": [{"rule_id": "RULE-017", "version": 2, "operation": "modify"}],
            "validation_targets": ["VAL-001@v1"],
            "run_refs": ["RUN-001@v1"],
            "evidence_refs": ["EVD-001@v1"],
            "defect_refs": [],
            "target_results": [{
                "target_ref": "VAL-001@v1", "result": "Pass",
                "evidence_refs": ["EVD-001@v1"], "unmet_conditions": [],
            }],
            "missing_or_expired": [], "failures": [], "quarantined_or_skipped": [],
            "unverified_scope": [], "risk_acceptances": [], "risks": [],
            "evidence": ["EVD-001@v1"],
            "updated_at": "2026-01-01T00:00:00+08:00",
            "execution_summary": {
                "selected": 1, "executed": 1, "passed": 1, "failed": 0,
                "blocked": 0, "skipped": 0, "not_run": 0,
            },
            "reason": "current evidence satisfies the rule-bound policy",
            "invalidation_conditions": [],
            "revalidation_conditions": [],
            "next_responsibility": "dev-spec",
            "handoff_refs": [],
        }

    def evidence(self):
        return {
            "protocol_version": "DEV-SUITE-8.1",
            "id": "EVD-001",
            "type": "validation-evidence",
            "change": "CHG-001",
            "version": 1,
            "status": "Valid",
            "owner": "validation-owner",
            "sources": ["RUN-001@v1", "TC-001@v1", "AC-031@v2"],
            "applies_to": {"target": "candidate-v1", "environment": "test"},
            "risks": [],
            "evidence": [],
            "updated_at": "2026-01-01T00:00:00+08:00",
            "run_ref": "RUN-001@v1",
            "test_refs": ["TC-001@v1"],
            "expected_sources": ["AC-031@v2"],
            "observations": ["unconfirmed request terminated at 15 minutes"],
            "raw_locators": ["reports/request-timeout.txt"],
            "validity": {"freshness_until": "2026-06-01T00:00:00+08:00", "invalidation_conditions": []},
        }

    def assertRejected(self, increment, gate, token):
        errors = self.validator.validate(increment, gate)
        self.assertTrue(errors)
        self.assertTrue(any(token in error for error in errors), errors)

    def test_confirmed_rule_sources(self):
        for index, replacement in [(0, None), (0, "REQ-999@v1"), (0, "REQ-001@v2"),
                                   (1, None), (1, "RULE-999@v1"), (1, "RULE-017@v3")]:
            with self.subTest(index=index, replacement=replacement):
                inc = self.increment()
                if replacement:
                    inc["sources"][index] = replacement
                else:
                    inc["sources"].pop(index)
                self.assertIn("sources", " ".join(self.validator.validate_increment(inc)))
        inc = self.increment()
        inc["sources"][0] = "TICKET-23@v1"
        inc["confirmation"]["rule_sources"]["RULE-017@v2"] = ["TICKET-23@v1"]
        self.assertEqual(self.validator.validate_increment(inc), [])
        for invalid in ["TICKET-23", "EVD-001@v1", "RUN-001@v1", "AC-031@v2", "REQ-@v1",
                        "REV-001@v1", "DEC-001@v1", "CTXF-001@v1", "rev-001@v1"]:
            inc["sources"][0] = invalid
            inc["confirmation"]["rule_sources"]["RULE-017@v2"] = [invalid]
            self.assertTrue(self.validator.validate_increment(inc), invalid)
        inc = self.increment()
        del inc["confirmation"]["rule_sources"]
        self.assertTrue(self.validator.validate_increment(inc))

    def test_preview_accepts_valid_binding_without_evidence(self):
        self.assertEqual(self.validator.validate(self.increment(), self.gate(), preview=True), [])

    def test_premerge_requires_documents_for_all_gate_evidence(self):
        self.assertRejected(self.increment(), self.gate(), "missing evidence documents: EVD-001@v1")
        gate = self.gate()
        gate["evidence_refs"].append("EVD-002@v1")
        path = self.write_evidence(self.temporary_directory(), self.evidence())[0]
        with patch.object(self.validator, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat("2026-02-01T00:00:00+08:00")
            errors = self.validator.validate(self.increment(), gate, [path])
        self.assertIn("missing evidence documents: EVD-002@v1", errors)

    def test_cli_distinguishes_preview_from_premerge_validation(self):
        paths = self.write_evidence(self.temporary_directory(), self.increment(), self.gate(), self.evidence())
        argv = [str(self.validator.__file__), str(paths[0]), str(paths[1])]
        with patch("builtins.print") as output:
            with patch.object(self.validator.sys, "argv", argv):
                self.assertEqual(self.validator.main(), 1)
            self.assertIn("missing evidence documents", output.call_args.args[0])
            with patch.object(self.validator.sys, "argv", [*argv, "--preview"]):
                self.assertEqual(self.validator.main(), 0)
            self.assertIn("preview only", output.call_args.args[0])
            with (
                patch.object(self.validator.sys, "argv", [*argv, "--evidence", str(paths[2])]),
                patch.object(self.validator, "datetime", wraps=datetime) as clock,
            ):
                clock.now.return_value = datetime.fromisoformat("2026-02-01T00:00:00+08:00")
                self.assertEqual(self.validator.main(), 0)

    def test_candidate_and_increment_version_must_match_exactly(self):
        gate = self.gate()
        gate["rule_increment_ref"] = "RULEINC-001@v2"
        self.assertRejected(self.increment(), gate, "rule_increment_ref")
        gate = self.gate()
        gate["candidate"]["version"] = "candidate-v2"
        self.assertRejected(self.increment(), gate, "candidate")

    def test_gate_target_and_environment_must_match_increment(self):
        for field in ("target", "environment"):
            with self.subTest(field=field):
                gate = self.gate()
                gate["applies_to"][field] = "different-scope"
                self.assertRejected(self.increment(), gate, f"applies_to.{field}")

    def test_stale_or_mismatched_base_is_rejected(self):
        for field, value in (("commit", "b" * 40), ("rule_library_version", "rules-v2")):
            with self.subTest(field=field):
                gate = self.gate()
                gate["base"][field] = value
                self.assertRejected(self.increment(), gate, "base")

    def test_entry_scope_must_be_exact_ordered_and_unique(self):
        gate = self.gate()
        gate["rule_entry_scope"][0]["operation"] = "add"
        self.assertRejected(self.increment(), gate, "exact")
        reversed_scope = self.increment()
        reversed_scope["entry_scope"] = [
            {"rule_id": "RULE-018", "version": 1, "operation": "modify"},
            {"rule_id": "RULE-017", "version": 2, "operation": "modify"},
        ]
        gate = self.gate()
        gate["rule_entry_scope"] = list(reversed(reversed_scope["entry_scope"]))
        self.assertRejected(reversed_scope, gate, "exact")
        duplicate = copy.deepcopy(self.increment())
        duplicate["entry_scope"].append(copy.deepcopy(duplicate["entry_scope"][0]))
        self.assertRejected(duplicate, self.gate(), "duplicates")

    def test_canonical_version_collision(self):
        inc = self.increment()
        inc["entry_scope"].append(dict(rule_id="RULE-017", version="v2", operation="remove"))
        self.assertIn("duplicates", " ".join(self.validator.validate_increment(inc)))

    def test_unversioned_criterion_cannot_disappear_from_coverage(self):
        inc = self.increment()
        inc["sources"].append("AC-999")
        self.assertIn("versioned", " ".join(self.validator.validate_increment(inc)))

    def test_exact_rule_coverage(self):
        inc, gate, ev = self.increment(), self.gate(), self.evidence()
        ev["validity"]["freshness_until"] = "2099-01-01T00:00:00+08:00"
        paths = self.write_evidence(self.temporary_directory(), ev)
        inc["entry_scope"].append(dict(rule_id="RULE-018", version=1, operation="remove"))
        inc["confirmation"]["scope"].append("RULE-018")
        inc["confirmation"]["rule_sources"]["RULE-018@v1"] = ["REQ-001@v1"]
        inc["sources"].append("RULE-018@v1")
        gate["rule_entry_scope"] = inc["entry_scope"]
        self.assertIn("rule_acceptance", " ".join(self.validator.validate_increment(inc)))
        row = dict(gate["rule_coverage"][0], rule_ref="RULE-018@v1")
        self.assertIn("rule_acceptance", " ".join(self.validator.validate(inc, gate, paths)))
        inc["rule_acceptance"] = {"RULE-017@v2": ["AC-031@v2"], "RULE-018@v1": ["AC-031@v2"]}
        self.assertIn("RULE-018@v1", " ".join(self.validator.validate(inc, gate, paths)))
        gate["rule_coverage"].append(row)
        self.assertEqual(self.validator.validate(inc, gate, paths), [])
        for key, value in (("test_ref","TC-999@v1"), ("ac_ref","AC-999@v1"),
                           ("target_ref","VAL-999@v1"), ("rule_ref","RULE-018@v2")):
            gate["rule_coverage"][1] = dict(row, **{key:value})
            self.assertTrue(self.validator.validate(inc, gate, paths), key)
        gate["rule_coverage"][1] = row
        ev["expected_sources"] = ["AC-999@v1"]
        self.assertTrue(self.validator.validate(inc, gate, self.write_evidence(paths[0].parent, ev)))

    def test_changed_timeout_also_covers_preserved_confirmed_branch(self):
        inc, gate, ev = self.increment(), self.gate(), self.evidence()
        preserved = "AC-032@v1"
        inc["sources"].append(preserved)
        inc["confirmation"]["scope"].append("AC-032")
        ev["validity"]["freshness_until"] = "2099-01-01T00:00:00+08:00"
        directory = self.temporary_directory()
        paths = self.write_evidence(directory, ev)
        self.assertIn("rule_coverage missing RULE-017@v2/AC-032@v1",
                      self.validator.validate(inc, gate, paths))

        gate["rule_coverage"].append(dict(gate["rule_coverage"][0], ac_ref=preserved))
        self.assertIn("missing target evidence", " ".join(self.validator.validate(inc, gate, paths)))
        ev["sources"].append(preserved)
        ev["expected_sources"].append(preserved)
        ev["observations"].append("confirmed requests continued after the timeout")
        self.assertEqual(self.validator.validate(inc, gate, self.write_evidence(directory, ev)), [])

    def test_swapping_criteria_between_rules_is_not_coverage(self):
        inc, gate, ev = self.increment(), self.gate(), self.evidence()
        inc["entry_scope"].append(dict(rule_id="RULE-018", version=1, operation="remove"))
        inc["confirmation"]["scope"].append("RULE-018")
        inc["confirmation"]["rule_sources"]["RULE-018@v1"] = ["REQ-001@v1"]
        inc["sources"].append("RULE-018@v1")
        inc["sources"].append("AC-032@v1")
        inc["rule_acceptance"] = {"RULE-017@v2": ["AC-031@v2"], "RULE-018@v1": ["AC-032@v1"]}
        gate["rule_entry_scope"] = inc["entry_scope"]
        gate["rule_coverage"].append(dict(gate["rule_coverage"][0], rule_ref="RULE-018@v1",
                                          ac_ref="AC-032@v1"))
        ev["validity"]["freshness_until"] = "2099-01-01T00:00:00+08:00"
        ev["expected_sources"].append("AC-032@v1")
        ev["sources"].append("AC-032@v1")
        paths = self.write_evidence(self.temporary_directory(), ev)
        self.assertEqual(self.validator.validate(inc, gate, paths), [])
        a, b = gate["rule_coverage"]
        a["ac_ref"], b["ac_ref"] = b["ac_ref"], a["ac_ref"]
        self.assertTrue(self.validator.validate(inc, gate, paths))

    def test_merge_requires_ready_and_confirmed_increment(self):
        for status in ("Draft", "Blocked", "MergeConflict", "Superseded"):
            with self.subTest(status=status):
                increment = self.increment()
                increment["status"] = status
                self.assertRejected(increment, self.gate(), "ReadyForMerge")
        merged = self.increment()
        merged["status"] = "Merged"
        self.assertRejected(merged, self.gate(), "ReadyForMerge")
        unconfirmed = self.increment()
        unconfirmed["confirmation"]["status"] = "Suggested"
        self.assertRejected(unconfirmed, self.gate(), "Confirmed")

    def test_gate_status_results_targets_and_evidence_are_closed(self):
        for status in ("Fail", "Blocked", "Expired", "NotAssessed"):
            with self.subTest(status=status):
                gate = self.gate()
                gate["status"] = status
                self.assertRejected(self.increment(), gate, "Pass")
        gate = self.gate()
        gate["target_results"][0]["result"] = "Fail"
        self.assertRejected(self.increment(), gate, "Pass")
        gate = self.gate()
        gate["validation_targets"].append("DVAL-001@v1")
        self.assertRejected(self.increment(), gate, "exactly in order")
        gate = self.gate()
        gate["target_results"][0]["evidence_refs"] = []
        self.assertRejected(self.increment(), gate, "evidence_refs")

    def test_gate_requires_authoritative_and_complete_evidence(self):
        cases = (
            ("validation_targets", lambda value: value.pop("validation_targets"), "missing required fields"),
            ("run_refs", lambda value: value.pop("run_refs"), "missing required fields"),
            ("execution_summary", lambda value: value.pop("execution_summary"), "missing required fields"),
            ("defect_refs", lambda value: value.pop("defect_refs"), "missing required fields"),
            ("handoff_refs", lambda value: value.pop("handoff_refs"), "missing required fields"),
            ("reason", lambda value: value.pop("reason"), "missing required fields"),
            ("confirmation_record", lambda value: value.update(confirmation="Confirmed"), "confirmation_record"),
        )
        for name, mutate, token in cases:
            with self.subTest(case=name):
                gate = self.gate()
                mutate(gate)
                self.assertRejected(self.increment(), gate, token)

    def write_evidence(self, directory, *documents):
        paths = []
        for index, document in enumerate(documents):
            path = directory / f"evidence-{index}.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            paths.append(path)
        return paths

    def temporary_directory(self):
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        directory = TEMP_ROOT / f"case-{uuid.uuid4().hex}"
        directory.mkdir()
        self.addCleanup(shutil.rmtree, directory, True)
        return directory

    def test_supplied_evidence_must_be_valid_and_current(self):
        directory = self.temporary_directory()
        evidence = self.evidence()
        path = self.write_evidence(directory, evidence)[0]
        with patch.object(self.validator, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat("2026-02-01T00:00:00+08:00")
            self.assertEqual(self.validator.validate(self.increment(), self.gate(), [path]), [])
        for status in ("Expired", "Revoked"):
            with self.subTest(status=status):
                document = self.evidence()
                document["status"] = status
                path = self.write_evidence(directory, document)[0]
                errors = self.validator.validate(self.increment(), self.gate(), [path])
                self.assertTrue(any("not Valid" in error for error in errors), errors)

    def test_premerge_rejects_evidence_that_expired_after_gate_assessment(self):
        path = self.write_evidence(self.temporary_directory(), self.evidence())[0]
        increment = self.increment()
        gate = self.gate()
        with patch.object(self.validator, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat("2026-07-01T00:00:00+08:00")
            errors = self.validator.validate(increment, gate, [path])
            self.assertTrue(any("stale at pre-merge check time" in error for error in errors), errors)
            increment["status"] = "Merged"
            self.assertEqual(
                self.validator.validate(increment, gate, [path], require_ready_status=False),
                [],
            )

    def test_evidence_identity_uses_exact_id_and_version(self):
        directory = self.temporary_directory()
        wrong_version = self.evidence()
        wrong_version["version"] = 2
        path = self.write_evidence(directory, wrong_version)[0]
        errors = self.validator.validate(self.increment(), self.gate(), [path])
        self.assertTrue(any("missing evidence documents" in error for error in errors), errors)

        current = self.evidence()
        path = self.write_evidence(directory, current, copy.deepcopy(current))[0:2]
        errors = self.validator.validate(self.increment(), self.gate(), path)
        self.assertTrue(any("duplicate evidence document identity" in error for error in errors), errors)

    def test_evidence_scope_candidate_and_freshness_must_match(self):
        cases = (
            ("environment", lambda value: value["applies_to"].update(environment="production"), "environment"),
            ("target", lambda value: value["applies_to"].update(target="candidate-v2"), "target"),
            ("explicit-candidate", lambda value: value["applies_to"].update(candidate_version="candidate-v2"), "candidate_version"),
            ("source-run", lambda value: value.update(
                run_ref="RUN-002@v1", sources=["RUN-002@v1", "TC-001@v1", "AC-031@v2"],
            ), "run_refs"),
            ("change", lambda value: value.update(change="CHG-002"), "change"),
            ("freshness", lambda value: value["validity"].update(freshness_until="2025-12-31T23:59:59+08:00"), "stale"),
            ("freshness-format", lambda value: value["validity"].update(freshness_until="tomorrow"), "freshness_until"),
            ("validity-container", lambda value: value.update(validity="invalid"), "validity must be an object"),
            ("validity-null", lambda value: value.update(validity=None), "validity must be an object"),
        )
        directory = self.temporary_directory()
        for name, mutate, token in cases:
            with self.subTest(case=name):
                document = self.evidence()
                mutate(document)
                path = self.write_evidence(directory, document)[0]
                errors = self.validator.validate(self.increment(), self.gate(), [path])
                self.assertTrue(any(token in error for error in errors), errors)

    def test_evidence_supports_shared_scope_fields_and_null_expiry(self):
        directory = self.temporary_directory()
        for field in ("candidate_version", "code_version", "build_version", "contract_version"):
            with self.subTest(field=field):
                evidence = self.evidence()
                evidence["applies_to"] = {field: "candidate-v1"}
                evidence["environment"] = "test"
                evidence["validity"]["freshness_until"] = None
                path = self.write_evidence(directory, evidence)[0]
                self.assertEqual(self.validator.validate(self.increment(), self.gate(), [path]), [])
                evidence["applies_to"][field] = "candidate-v2"
                path = self.write_evidence(directory, evidence)[0]
                errors = self.validator.validate(self.increment(), self.gate(), [path])
                self.assertTrue(any("target" in error for error in errors), errors)

    def test_structured_scope_matches_exact_identity_values(self):
        directory = self.temporary_directory()
        increment, gate = self.increment(), self.gate()
        scope = {
            "target": {"locator": "builds/handler", "version": "candidate-v1"},
            "environment": {"locator": "environments/handler-test", "digest": "test"},
        }
        increment["applies_to"] = copy.deepcopy(scope)
        gate["applies_to"] = copy.deepcopy(scope)
        evidence = self.evidence()
        evidence["validity"]["freshness_until"] = None
        evidence["applies_to"] = {
            "candidate_version": copy.deepcopy(scope["target"]),
            "environment": copy.deepcopy(scope["environment"]),
        }
        path = self.write_evidence(directory, evidence)[0]
        self.assertEqual(self.validator.validate(increment, gate, [path]), [])

        for key, locator, token in (
            ("candidate_version", "builds/other", "target"),
            ("environment", "environments/production", "environment"),
        ):
            with self.subTest(key=key):
                wrong = copy.deepcopy(evidence)
                wrong["applies_to"][key]["locator"] = locator
                path = self.write_evidence(directory, wrong)[0]
                errors = self.validator.validate(increment, gate, [path])
                self.assertTrue(any(token in error for error in errors), errors)

        path = self.write_evidence(directory, evidence)[0]
        errors = self.validator.validate(self.increment(), self.gate(), [path])
        self.assertTrue(any("environment" in error for error in errors), errors)

    def test_historical_review_rejects_invalid_gate_calendar_date(self):
        increment, gate, evidence = self.increment(), self.gate(), self.evidence()
        increment["status"] = "Merged"
        gate["updated_at"] = "2026-02-30T00:00:00+08:00"
        evidence["validity"]["freshness_until"] = "2026-01-31T00:00:00+08:00"
        path = self.write_evidence(self.temporary_directory(), evidence)[0]
        errors = self.validator.validate(increment, gate, [path], require_ready_status=False)
        self.assertTrue(any("updated_at" in error for error in errors), errors)

    def test_merged_increment_uses_same_binding_check_without_merge_transition(self):
        increment = self.increment()
        increment["status"] = "Merged"
        self.assertEqual(
            self.validator.validate(
                increment,
                self.gate(),
                self.write_evidence(self.temporary_directory(), self.evidence()),
                require_ready_status=False,
            ),
            [],
        )

    def test_unresolved_issue_without_risk_acceptance_blocks_merge(self):
        for field in ("missing_or_expired", "failures", "quarantined_or_skipped", "unverified_scope"):
            with self.subTest(field=field):
                gate = self.gate()
                gate[field] = ["ISSUE-001"]
                self.assertRejected(self.increment(), gate, "scoped risk acceptance")

    def test_exact_live_policy_scoped_risk_acceptance_can_unblock_one_target(self):
        gate = self.gate()
        gate["target_results"][0]["result"] = "Fail"
        gate["risk_acceptances"] = [{
            "accepted_by": "quality-owner",
            "authority": "project-quality-policy",
            "reason": "compatibility risk explicitly accepted for this candidate",
            "tracking_ref": "RISK-001",
            "rule_version": "gate-policy-v1",
            "scope": ["VAL-001@v1"],
            "invalidation_conditions": ["candidate or validation target changes"],
            "expires_at": "2026-06-01T00:00:00+08:00",
        }]
        evidence = self.evidence()
        evidence["validity"]["freshness_until"] = "2026-08-01T00:00:00+08:00"
        path = self.write_evidence(self.temporary_directory(), evidence)[0]
        increment = self.increment()
        with patch.object(self.validator, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat("2026-02-01T00:00:00+08:00")
            self.assertEqual(self.validator.validate(increment, gate, [path]), [])
            clock.now.return_value = datetime.fromisoformat(gate["risk_acceptances"][0]["expires_at"])
            errors = self.validator.validate(increment, gate, [path])
            self.assertTrue(any("scoped risk acceptance" in error for error in errors), errors)
            gate["target_results"][0]["result"] = "Pass"
            self.assertEqual(self.validator.validate(increment, gate, [path]), [])
            gate["target_results"][0]["result"] = "Fail"
            increment["status"] = "Merged"
            self.assertEqual(
                self.validator.validate(increment, gate, [path], require_ready_status=False), []
            )

    def test_risk_acceptance_must_be_current_exact_and_match_policy(self):
        def accepted_gate():
            gate = self.gate()
            gate["target_results"][0]["result"] = "Blocked"
            gate["risk_acceptances"] = [{
                "accepted_by": "quality-owner",
                "authority": "project-quality-policy",
                "reason": "compatibility risk explicitly accepted for this candidate",
                "tracking_ref": "RISK-001",
                "rule_version": "gate-policy-v1",
                "scope": ["VAL-001@v1"],
                "invalidation_conditions": ["candidate or validation target changes"],
                "expires_at": "2026-06-01T00:00:00+08:00",
            }]
            return gate

        cases = (
            ("expired", "expires_at", "2026-01-01T00:00:00+08:00", "after the gate assessment"),
            ("scope", "scope", ["DVAL-999@v1"], "to pass or have scoped risk acceptance"),
            ("policy", "rule_version", "gate-policy-v2", "must match the gate rule_version"),
        )
        for name, field, value, token in cases:
            with self.subTest(case=name):
                gate = accepted_gate()
                gate["risk_acceptances"][0][field] = value
                self.assertRejected(self.increment(), gate, token)


if __name__ == "__main__":
    unittest.main()
