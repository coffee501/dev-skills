from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import subprocess
import sys
import unittest
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / "tests" / ".fixtures-evidence"


def load_validator():
    path = ROOT / "scripts" / "validate_rule_merge.py"
    spec = importlib.util.spec_from_file_location("rule_merge_validator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RuleMergeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validator = load_validator()

    def increment(self):
        return {
            "id": "RULEINC-001",
            "version": 1,
            "status": "Merged",
            "type": "rule-increment",
            "protocol_version": "DEV-SUITE-8.1",
            "change": "CHG-001",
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

    def archive(self):
        return {
            "protocol_version": "DEV-SUITE-8.1", "id": "ARCH-001", "type": "rule-archive",
            "change": "CHG-001", "archive_identity": {"id": "ARCH-001", "version": 1},
            "rule_increment": {"id": "RULEINC-001", "version": 1},
            "base": {"repository": "example/project", "commit": "a" * 40, "rule_library_version": "rules-v3"},
            "candidate": {"id": "build-001", "version": "candidate-v1"},
            "entry_scope": [{"rule_id": "RULE-017", "version": 2, "operation": "modify"}],
            "confirmation_refs": ["CONF-001@v1"], "gate_ref": "GATE-001@v1",
            "evidence_refs": ["EVD-001@v1"], "result_locations": ["request/timeout.md#RULE-017"],
            "diff_summary": "changed confirmation timeout from 30 to 15 minutes",
            "guard_results": {"increment_gate": "Pass", "index": "Pass", "archive": "Pass"},
            "updated_at": "2026-01-01T00:00:00+08:00",
        }

    def impact(self):
        return {
            "protocol_version": "DEV-SUITE-8.1", "id": "HOF-001", "type": "handoff",
            "change": "CHG-001", "version": 1, "status": "Prepared", "owner": "spec-owner",
            "from": "dev-spec", "to": "dev-orch", "reason": "rule increment merged",
            "sources": ["RULEINC-001@v1"], "inputs": ["RULE-017@v2"],
            "preserved_behavior": ["RULE-018@v1"], "decisions": [], "unresolved": [],
            "invalidated": ["TC-001@v1", "GATE-001@v1"],
            "expected_outputs": ["TC successor", "GATE successor"],
            "entry_conditions": ["identify known consumers"],
            "applies_to": {"target": "project-spec", "environment": "repository"},
            "risks": [], "evidence": [], "updated_at": "2026-01-01T00:00:00+08:00",
            "known_consumers": ["TC-001@v1"],
            "unknown_consumer_boundaries": ["external consumers not indexed by repository"],
        }

    def assertRejected(self, increment, archive, impact, *args):
        token = args[-1]
        gate = args[0] if len(args) == 2 else None
        errors = self.validator.validate_merge(increment, archive, impact, gate)
        self.assertTrue(errors)
        self.assertTrue(any(token in error for error in errors), errors)

    def gate(self):
        return {
            "protocol_version": "DEV-SUITE-8.1",
            "id": "GATE-001",
            "type": "validation-gate",
            "change": "CHG-001",
            "version": 1,
            "status": "Pass",
            "confirmation": "Suggested",
            "confirmation_record": None,
            "owner": "validation-owner",
            "sources": ["VAL-001@v1", "RUN-001@v1", "EVD-001@v1"],
            "applies_to": {"target": "candidate-v1", "environment": "test"},
            "rule_version": "gate-policy-v1",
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
                "target_ref": "VAL-001@v1",
                "result": "Pass",
                "evidence_refs": ["EVD-001@v1"],
                "unmet_conditions": [],
            }],
            "execution_summary": {
                "selected": 1, "executed": 1, "passed": 1, "failed": 0,
                "blocked": 0, "skipped": 0, "not_run": 0,
            },
            "missing_or_expired": [],
            "failures": [],
            "quarantined_or_skipped": [],
            "unverified_scope": [],
            "risk_acceptances": [],
            "reason": "current evidence satisfies the rule-bound policy",
            "invalidation_conditions": [],
            "revalidation_conditions": [],
            "next_responsibility": "dev-spec",
            "handoff_refs": [],
            "risks": [],
            "evidence": ["EVD-001@v1"],
            "updated_at": "2026-01-01T00:00:00+08:00",
        }

    def evidence(self):
        return {
            "protocol_version": "DEV-SUITE-8.1", "id": "EVD-001",
            "type": "validation-evidence", "change": "CHG-001", "version": 1,
            "status": "Valid", "owner": "validation-owner",
            "sources": ["RUN-001@v1", "TC-001@v1", "AC-031@v2"],
            "applies_to": {"target": "candidate-v1", "environment": "test"},
            "risks": [], "evidence": [],
            "updated_at": "2026-01-01T00:00:00+08:00",
            "run_ref": "RUN-001@v1", "test_refs": ["TC-001@v1"],
            "expected_sources": ["AC-031@v2"],
            "observations": ["unconfirmed request terminated at 15 minutes"],
            "raw_locators": ["reports/request-timeout.txt"],
            "validity": {"freshness_until": "2026-06-01T00:00:00+08:00", "invalidation_conditions": []},
        }

    def evidence_path(self):
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        directory = TEMP_ROOT / f"case-{uuid.uuid4().hex}"
        directory.mkdir()
        self.addCleanup(shutil.rmtree, directory, True)
        path = directory / "EVD-001.json"
        path.write_text(json.dumps(self.evidence()), encoding="utf-8")
        return path

    def test_external_rule_base_survives_merge_and_rejects_drift(self):
        inc, gate, archive = self.increment(), self.gate(), self.archive()
        snapshot = dict(system="catalog", locator="rules/active", digest="sha256:" + "c" * 64)
        base = dict(rule_library_version="v3", external_snapshot=snapshot)
        for item in (inc, gate, archive):
            item["base"] = copy.deepcopy(base)
        path = self.evidence_path()
        def check():
            return self.validator.validate_merge(inc, archive, self.impact(), gate, [path])
        self.assertEqual(check(), [])
        gate["base"]["external_snapshot"]["digest"] = "sha256:" + "d" * 64
        self.assertIn("base", " ".join(check()))
        for invalid in (dict(base, commit="a" * 40, repository="repo"),
                        dict(base, external_snapshot=dict(snapshot, digest="latest")),
                        dict(base, external_snapshot=dict(snapshot, locator="")),
                        dict(base, rule_library_version="")):
            inc["base"] = archive["base"] = gate["base"] = invalid
            self.assertIn("base", " ".join(check()))

    def test_pending_archive_distinguishes_external_snapshots(self):
        allocator = self.validator._load("allocator", ROOT / "scripts" / "archive_rule_increment.py")
        inc = self.increment()
        inc["change"] = "CHG-PENDING-1"
        snapshot = dict(system="catalog", locator="rule", digest="sha256:" + "a" * 64)
        inc["base"] = dict(rule_library_version="v1", external_snapshot=snapshot)
        first = allocator.derive_pending_archive_id(inc)
        snapshot["digest"] = "sha256:" + "b" * 64
        self.assertNotEqual(first, allocator.derive_pending_archive_id(inc))

    def test_merge_rechecks_upstream_bindings(self):
        path = self.evidence_path()
        for index, wrong in [(0, "REQ-999@v9"), (1, "RULE-017@v3")]:
            inc = self.increment()
            inc["sources"][index] = wrong
            errors = self.validator.validate_merge(inc, self.archive(), self.impact(), self.gate(), [path])
            self.assertIn("sources", " ".join(errors))

    def test_file_target_and_mixed_rule_versions(self):
        inc, gate, archive = self.increment(), self.gate(), self.archive()
        evd, impact = self.evidence(), self.impact()
        for item in (inc, gate, evd):
            item["applies_to"]["target"] = "handler.py"
        inc["entry_scope"].append({"rule_id": "RULE-018", "version": "1.3", "operation": "add"})
        inc["confirmation"]["scope"].append("RULE-018")
        inc["confirmation"]["rule_sources"]["RULE-018@1.3"] = ["REQ-001@v1"]
        inc["sources"].append("RULE-018@1.3")
        inc["rule_acceptance"] = {"RULE-017@v2": ["AC-031@v2"], "RULE-018@1.3": ["AC-031@v2"]}
        gate["rule_coverage"].append(dict(gate["rule_coverage"][0], rule_ref="RULE-018@1.3"))
        gate["rule_entry_scope"] = archive["entry_scope"] = inc["entry_scope"]
        impact.update(invalidated=[], preserved_behavior=["Other capabilities unchanged"])
        path = self.evidence_path()

        def errors():
            path.write_text(json.dumps(evd), encoding="utf-8")
            return " ".join(self.validator.validate_merge(inc, archive, impact, gate, [path]))

        self.assertIn("does not identify", errors())
        evd["applies_to"]["candidate_version"] = inc["candidate"]["version"]
        self.assertIn("RULE-018@1.3", errors())
        impact["inputs"].append("RULE-018@1.3")
        self.assertIn("impact_assessment", errors())
        impact["impact_assessment"] = {
            "status": "Unknown", "scope": ["request handler"], "basis": ["External consumers not indexed"]
        }
        self.assertEqual(errors(), "")

    def baseline_increment(self):
        increment = self.increment()
        increment["work_kind"] = "baseline"
        increment.pop("candidate")
        increment["entry_scope"][0]["operation"] = "add"
        increment["baseline"] = {
            "system_version": "release-v1", "authority_ref": "POLICY-001@v1",
            "evidence_refs": ["HIST-001@v1"],
        }
        return increment

    def baseline_archive(self):
        archive = self.archive()
        archive.pop("candidate")
        archive.pop("gate_ref")
        archive["baseline"] = copy.deepcopy(self.baseline_increment()["baseline"])
        archive["entry_scope"][0]["operation"] = "add"
        archive["evidence_refs"] = ["HIST-001@v1"]
        return archive

    def test_baseline_merge_requires_confirmed_traceable_evidence_without_gate(self):
        increment, archive = self.baseline_increment(), self.baseline_archive()
        self.assertEqual(self.validator.validate_merge(increment, archive, self.impact(), None), [])
        for field, value in (("authority_ref", ""), ("evidence_refs", []), ("system_version", "")):
            with self.subTest(field=field):
                bad = copy.deepcopy(increment)
                bad["baseline"][field] = value
                errors = self.validator.validate_merge(bad, archive, self.impact(), None)
                self.assertTrue(any(field in error for error in errors), errors)
        bad = copy.deepcopy(increment)
        bad["confirmation"]["status"] = "Suggested"
        self.assertTrue(any("Confirmed" in e for e in self.validator.validate_merge(bad, archive, self.impact(), None)))
        bad = copy.deepcopy(increment)
        bad["entry_scope"][0]["operation"] = "modify"
        self.assertTrue(any("only permits" in e for e in self.validator.validate_merge(bad, archive, self.impact(), None)))
        archive["evidence_refs"] = ["HIST-002@v1"]
        self.assertTrue(any("evidence_refs" in e for e in self.validator.validate_merge(increment, archive, self.impact(), None)))

    def test_baseline_premerge_status_and_gate_are_explicit(self):
        increment = self.baseline_increment()
        increment["status"] = "ReadyForMerge"
        validator = self.validator._load("increment_baseline_test", ROOT / "scripts" / "validate_rule_increment.py")
        self.assertEqual(validator.validate(increment, None), [])
        self.assertTrue(any("must not use" in e for e in validator.validate(increment, self.gate())))

    def test_baseline_cli_needs_no_gate_or_evidence_files(self):
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        directory = TEMP_ROOT / f"baseline-cli-{uuid.uuid4().hex}"
        directory.mkdir()
        self.addCleanup(shutil.rmtree, directory, True)
        increment = self.baseline_increment()
        paths = []
        for name, document in (("increment", increment), ("archive", self.baseline_archive()), ("impact", self.impact())):
            path = directory / f"{name}.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            paths.append(str(path))
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_rule_merge.py"), *paths],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        increment["status"] = "ReadyForMerge"
        Path(paths[0]).write_text(json.dumps(increment), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_rule_increment.py"), paths[0]],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_evidence_cannot_complete_merge_review(self):
        errors = self.validator.validate_merge(
            self.increment(), self.archive(), self.impact(), self.gate()
        )
        self.assertTrue(any("EVD-001@v1" in error for error in errors), errors)

    def test_evidence_must_exist_at_gate_assessment(self):
        path = self.evidence_path()
        evidence = self.evidence()
        evidence["updated_at"] = "2026-01-02T00:00:00+08:00"
        path.write_text(json.dumps(evidence), encoding="utf-8")
        errors = self.validator.validate_merge(
            self.increment(), self.archive(), self.impact(), self.gate(), [path]
        )
        self.assertTrue(any("later than gate assessment" in error for error in errors), errors)

    def test_malformed_gate_evidence_refs_return_errors(self):
        for invalid in ({}, []):
            with self.subTest(invalid=invalid):
                gate = self.gate()
                gate["evidence_refs"] = [invalid]
                errors = self.validator.validate_merge(
                    self.increment(), self.archive(), self.impact(), gate, [self.evidence_path()]
                )
                self.assertTrue(errors)

    def test_malformed_impact_fields_return_errors(self):
        for field, value in (("sources", None), ("inputs", [{}]), ("inputs", [[]])):
            with self.subTest(field=field, value=value):
                impact = self.impact()
                impact[field] = value
                errors = self.validator.validate_merge(
                    self.increment(), self.archive(), impact, self.gate(), [self.evidence_path()]
                )
                self.assertTrue(any(field in error for error in errors), errors)

    def test_malformed_evidence_status_returns_errors(self):
        path = self.evidence_path()
        evidence = self.evidence()
        evidence["status"] = {}
        path.write_text(json.dumps(evidence), encoding="utf-8")
        errors = self.validator.validate_merge(
            self.increment(), self.archive(), self.impact(), self.gate(), [path]
        )
        self.assertTrue(any("invalid status" in error for error in errors), errors)

    def test_supplied_gate_must_match_archive_reference_and_increment_binding(self):
        self.assertEqual(
            self.validator.validate_merge(self.increment(), self.archive(), self.impact(), self.gate(), [self.evidence_path()]),
            [],
        )

        gate = copy.deepcopy(self.gate())
        gate["version"] = 2
        self.assertRejected(self.increment(), self.archive(), self.impact(), gate, "gate_ref")

        gate = copy.deepcopy(self.gate())
        gate["candidate"]["version"] = "candidate-v2"
        self.assertRejected(self.increment(), self.archive(), self.impact(), gate, "candidate")

    def test_merged_archive_and_prepared_impact_require_gate(self):
        self.assertEqual(
            self.validator.validate_merge(
                self.increment(),
                self.archive(),
                self.impact(),
                self.gate(),
                [self.evidence_path()],
            ),
            [],
        )
        errors = self.validator.validate_merge(
            self.increment(),
            self.archive(),
            self.impact(),
            None,
        )
        self.assertTrue(any("gate must be a JSON object" in error for error in errors), errors)

    def test_increment_must_already_be_merged(self):
        increment = self.increment()
        increment["status"] = "ReadyForMerge"
        self.assertRejected(increment, self.archive(), self.impact(), self.gate(), "Merged")

    def test_merge_revalidates_increment_structure(self):
        for field in ("protocol_version", "owner", "confirmation", "archive_identity", "updated_at"):
            with self.subTest(field=field):
                increment = copy.deepcopy(self.increment())
                increment.pop(field)
                errors = self.validator.validate_merge(
                    increment, self.archive(), self.impact(), self.gate()
                )
                self.assertTrue(any("rule increment missing fields" in error for error in errors), errors)

    def test_archive_must_match_identity_scope_and_versions(self):
        cases = (
            ("identity", lambda value: value.update(archive_identity={"id": "ARCH-002", "version": 1}), "identity"),
            ("increment", lambda value: value["rule_increment"].update(version=2), "rule_increment"),
            ("change", lambda value: value.update(change="CHG-002"), "change"),
            ("base", lambda value: value["base"].update(commit="b" * 40), "base"),
            ("candidate", lambda value: value["candidate"].update(version="candidate-v2"), "candidate"),
            ("scope", lambda value: value["entry_scope"][0].update(operation="add"), "entry_scope"),
        )
        for name, mutate, token in cases:
            with self.subTest(case=name):
                archive = copy.deepcopy(self.archive())
                mutate(archive)
                self.assertRejected(self.increment(), archive, self.impact(), self.gate(), token)

    def test_archive_must_record_confirmation_gate_results_and_diff(self):
        for field in ("confirmation_refs", "gate_ref", "result_locations", "diff_summary", "guard_results"):
            with self.subTest(field=field):
                archive = copy.deepcopy(self.archive())
                archive.pop(field)
                self.assertRejected(self.increment(), archive, self.impact(), self.gate(), field)

    def test_all_required_archive_guards_must_pass(self):
        for guard in ("increment_gate", "index", "archive"):
            for result in (None, "Fail"):
                with self.subTest(guard=guard, result=result):
                    archive = self.archive()
                    if result is None:
                        archive["guard_results"].pop(guard)
                    else:
                        archive["guard_results"][guard] = result
                    self.assertRejected(
                        self.increment(), archive, self.impact(), self.gate(), f"guard_results.{guard}"
                    )

    def test_impact_must_match_merged_increment_and_cover_all_entry_versions(self):
        cases = (
            ("source", lambda value: value.update(sources=["RULEINC-002@v1"]), "sources"),
            ("inputs", lambda value: value.update(inputs=["RULE-018@v1"]), "inputs"),
            ("unknown", lambda value: value.update(unknown_consumer_boundaries=[]), "unknown consumer"),
            ("outputs", lambda value: value.update(expected_outputs=[]), "expected_outputs"),
            ("prepared", lambda value: value.update(status="Accepted"), "Prepared"),
        )
        for name, mutate, token in cases:
            with self.subTest(case=name):
                impact = copy.deepcopy(self.impact())
                mutate(impact)
                self.assertRejected(self.increment(), self.archive(), impact, self.gate(), token)

    def test_archive_gate_reference_must_resolve_to_supplied_gate(self):
        cases = (
            ("version", lambda value: value.update(gate_ref="GATE-001@v2"), "gate_ref"),
            ("change", lambda value: value.update(change="CHG-002"), "change"),
            ("candidate", lambda value: value["candidate"].update(version="candidate-v2"), "candidate"),
            ("base", lambda value: value["base"].update(commit="b" * 40), "base"),
            ("scope", lambda value: value["entry_scope"][0].update(operation="add"), "entry_scope"),
        )
        for name, mutate, token in cases:
            with self.subTest(case=name):
                archive = self.archive()
                mutate(archive)
                self.assertRejected(
                    self.increment(), archive, self.impact(), self.gate(), token
                )

    def test_archive_evidence_must_resolve_to_supplied_gate(self):
        cases = (
            ("different", ["EVD-002@v1"], ["EVD-001@v1"], "evidence_refs"),
            ("extra", ["EVD-001@v1", "EVD-002@v1"], ["EVD-001@v1"], "evidence_refs"),
            ("duplicate", ["EVD-001@v1", "EVD-001@v1"], ["EVD-001@v1"], "duplicates"),
            (
                "gate-duplicate",
                ["EVD-001@v1"],
                ["EVD-001@v1", "EVD-001@v1"],
                "gate evidence_refs must not contain duplicates",
            ),
        )
        for name, refs, gate_refs, token in cases:
            with self.subTest(case=name):
                archive = copy.deepcopy(self.archive())
                archive["evidence_refs"] = refs
                gate = self.gate()
                gate["evidence_refs"] = gate_refs
                errors = self.validator.validate_merge(
                    self.increment(), archive, self.impact(), gate
                )
                self.assertTrue(any(token in error for error in errors), errors)

    def test_cli_requires_explicit_versioned_gate(self):
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        directory = TEMP_ROOT / f"cli-{uuid.uuid4().hex}"
        directory.mkdir()
        self.addCleanup(shutil.rmtree, directory, True)
        paths = []
        for name, document in (
            ("RULEINC.json", self.increment()),
            ("ARCHIVE.json", self.archive()),
            ("HOF.json", self.impact()),
        ):
            path = directory / name
            path.write_text(json.dumps(document), encoding="utf-8")
            paths.append(str(path))
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_rule_merge.py"), *paths],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("--gate", result.stderr)

    def test_weak_or_fake_gate_cannot_complete_merge(self):
        gate = self.gate()
        gate.pop("target_results")
        self.assertRejected(
            self.increment(), self.archive(), self.impact(), gate, "missing required fields"
        )
        fake = {
            "id": "GATE-001", "type": "validation-gate", "change": "CHG-001",
            "version": 1, "status": "Pass", "rule_version": "gate-policy-v1",
            "rule_increment_ref": "RULEINC-001@v1",
            "candidate": self.increment()["candidate"],
            "base": self.increment()["base"],
            "rule_entry_scope": self.increment()["entry_scope"],
        }
        errors = self.validator.validate_merge(
            self.increment(), self.archive(), self.impact(), fake
        )
        self.assertTrue(any("missing required fields" in error for error in errors), errors)

    def test_supplied_evidence_is_revalidated_after_merge(self):
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        directory = TEMP_ROOT / f"case-{uuid.uuid4().hex}"
        directory.mkdir()
        self.addCleanup(shutil.rmtree, directory, True)
        path = directory / "EVD-001.json"
        evidence = self.evidence()
        path.write_text(json.dumps(evidence), encoding="utf-8")
        self.assertEqual(
            self.validator.validate_merge(
                self.increment(), self.archive(), self.impact(), self.gate(), [path]
            ),
            [],
        )
        evidence["status"] = "Revoked"
        path.write_text(json.dumps(evidence), encoding="utf-8")
        errors = self.validator.validate_merge(
            self.increment(), self.archive(), self.impact(), self.gate(), [path]
        )
        self.assertTrue(any("not Valid" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
