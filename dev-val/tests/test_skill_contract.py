from __future__ import annotations

import importlib.util
import json
import re
import unittest
from unittest.mock import patch
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = SKILL_ROOT.parent


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SkillContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        cls.manifest = (SKILL_ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")
        cls.validator = load_module("dev_val_validator", SKILL_ROOT / "scripts" / "validate_artifact.py")
        cls.normalizer = load_module("dev_val_normalizer", SKILL_ROOT / "scripts" / "normalize_test_report.py")

    def test_execution_and_handoff_contracts_are_reachable(self) -> None:
        for resource in ("execution-safety.md", "validation-workflow.md", "outline.md", "rule-impact.md"):
            self.assertIn(resource, self.skill)
        workflow = (SKILL_ROOT / "references/validation-workflow.md").read_text("utf8")
        for token in ("VAL", "DVAL", "unverified_scope", "Prepared HOF", "dev-fia", "FIA", "RUN", "EVD"):
            with self.subTest(token=token):
                self.assertIn(token, workflow)
        for token in ("rule_coverage", "unverified_scope", "Changed", "Unchanged", "Unknown", "Disabled"):
            self.assertIn(token, self.skill)

    def test_output_guide_covers_validator_fields_without_prefilling_outcomes(self) -> None:
        guide = (SKILL_ROOT / "references/output-contracts.md").read_text("utf8")
        fields = self.validator.COMMON_FIELDS | self.validator.GATE_8_0_REQUIRED
        fields |= self.validator.RULE_BINDING_FIELDS | self.validator.EXECUTION_SUMMARY_FIELDS
        for kind, rule in self.validator.TYPE_RULES.items():
            self.assertIn(kind, guide)
            fields |= rule["required"]
        identifiers = set(re.findall(r"[a-z][a-z_]*", guide))
        self.assertFalse(fields - identifiers)
        self.assertNotRegex(guide, r"(?m)^\s*(?:status|classification):\s*(?:Pass(?:ed)?|Valid|ProductFailure)\s*$")

    def test_frontmatter_and_activation_policy(self) -> None:
        match = re.match(r"\A---\n(?P<body>.*?)\n---\n", self.skill, re.DOTALL)
        self.assertIsNotNone(match)
        keys = re.findall(r"(?m)^([A-Za-z0-9_-]+):", match.group("body"))
        self.assertEqual(sorted(keys), ["description", "name"])
        self.assertRegex(match.group("body"), r"(?m)^name: dev-val$")
        self.assertIn("$dev-val", self.manifest)
        self.assertRegex(self.manifest, r"allow_implicit_invocation:\s*false")

    def test_skill_is_active_and_bounded(self) -> None:
        required = [
            "RUN", "EVD", "DEFECT", "GATE", "dev-test", "dev-impl",
            "scripts/validate_artifact.py", "scripts/normalize_test_report.py",
            *self.validator.FAILURE_CLASSES,
        ]
        for value in required:
            self.assertIn(value, self.skill)
        self.assertNotIn("Initial scaffold", self.skill)
        self.assertNotIn("当前骨架状态", self.skill)

    def test_required_resources_exist(self) -> None:
        required = [
            "execution-safety.md",
            "execution-model.md",
            "evidence-model.md",
            "failure-governance.md",
            "gate-evaluation.md",
            "non-functional-execution.md",
            "output-contracts.md",
            "outline.md",
            "review-checklist.md",
        ]
        for name in required:
            self.assertTrue((SKILL_ROOT / "references" / name).is_file(), name)

    def test_markdown_links_resolve(self) -> None:
        pattern = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)")
        for path in SKILL_ROOT.rglob("*.md"):
            for target in pattern.findall(path.read_text(encoding="utf-8")):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target):
                    continue
                resolved = (path.parent / target).resolve()
                self.assertTrue(resolved.exists(), f"broken link: {path} -> {target}")
                self.assertTrue(
                    resolved.is_relative_to(SKILL_ROOT.resolve())
                    or resolved.is_relative_to((SUITE_ROOT / "dev-orch").resolve()),
                    f"unexpected package dependency: {path} -> {target}",
                )

    def test_behavior_cases_cover_safety_and_gate_edges(self) -> None:
        document = json.loads((SKILL_ROOT / "tests" / "behavior-cases.json").read_text(encoding="utf-8"))
        self.assertEqual(document["schema_version"], 1)
        cases = {case["id"]: case for case in document["cases"]}
        required = {
            "targeted-local-validation",
            "missing-expected-source",
            "shared-environment-unknown-side-effects",
            "production-experiment-routing",
            "flaky-retry-preserves-first-failure",
            "external-ci-evidence-import",
            "gate-with-expired-evidence",
            "rule-coverage-without-handoff-evidence",
            "negative-code-fix-request",
            "complete-validation-produces-closure-gate",
            "equivalent-report-layouts",
            "incremental-scope-and-contract-drift",
            "applicability-unknown",
            "applicability-confirmed",
            "applicability-excluded",
            "reuse-undetermined",
            "reuse-equivalent",
            "reuse-material-change",
            "effect-count-unknown",
            "effect-count-unmapped",
            "effect-count-split",
            "effect-count-duplicate",
            "independent-expiry",
        }
        self.assertEqual(len(cases), len(document["cases"]))
        self.assertFalse(required - cases.keys())
        for case in cases.values():
            self.assertTrue(case["request"].strip())
            self.assertTrue(case["expected_invariants"])
            self.assertTrue(case["forbidden_outcomes"])

    def test_artifact_validator(self) -> None:
        valid = {
            "protocol_version": "DEV-SUITE-7.0",
            "id": "EVD-001",
            "type": "validation-evidence",
            "change": "CHG-PENDING-001",
            "version": 1,
            "status": "Valid",
            "owner": "validator",
            "sources": ["RUN-001@v1", "AC-001@v1"],
            "risks": [],
            "evidence": ["report.xml"],
            "updated_at": "2026-08-14T12:00:00+08:00",
            "run_ref": "RUN-001@v1",
            "test_refs": ["TC-001@v1"],
            "expected_sources": ["AC-001@v1"],
            "observations": ["passed"],
            "raw_locators": ["report.xml"],
            "applies_to": {"target": "abc123", "environment": "local"},
            "validity": {"invalidation_conditions": []},
        }
        self.assertEqual(self.validator.validate_artifact(valid), [])
        invalid = dict(valid, id="RUN-001", raw_locators=[])
        errors = self.validator.validate_artifact(invalid)
        self.assertTrue(any("id must start" in error for error in errors))
        self.assertTrue(any("raw_locators" in error for error in errors))

    def test_8_0_gate_requires_traceable_closure_fields(self) -> None:
        gate = {
            "protocol_version": "DEV-SUITE-8.0",
            "id": "GATE-001",
            "type": "validation-gate",
            "change": "CHG-001",
            "version": 1,
            "status": "Pass",
            "confirmation": "Suggested",
            "confirmation_record": None,
            "owner": "validation-owner",
            "sources": ["VAL-001@v1", "RUN-001@v1", "EVD-001@v1"],
            "applies_to": {"target": "abc123", "environment": "test"},
            "rule_version": "policy-v1",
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
            "reason": "all required targets have valid evidence",
            "invalidation_conditions": [],
            "revalidation_conditions": [],
            "next_responsibility": "dev-orch",
            "handoff_refs": [],
            "risks": [],
            "evidence": ["EVD-001@v1"],
            "updated_at": "2026-09-12T12:00:00+08:00",
        }
        self.assertEqual(self.validator.validate_artifact(gate), [])

        missing_run_refs = dict(gate)
        missing_run_refs.pop("run_refs")
        errors = self.validator.validate_artifact(missing_run_refs)
        self.assertTrue(any("run_refs" in error for error in errors))

        invalid_target = dict(gate)
        invalid_target["target_results"] = [dict(gate["target_results"][0], result="Unknown")]
        errors = self.validator.validate_artifact(invalid_target)
        self.assertTrue(any("valid gate result" in error for error in errors))

        incomplete_targets = dict(gate)
        incomplete_targets["validation_targets"] = ["VAL-001@v1", "DVAL-001@v1"]
        errors = self.validator.validate_artifact(incomplete_targets)
        self.assertTrue(any("cover validation_targets exactly" in error for error in errors))

        unproven_confirmation = dict(gate, confirmation="Confirmed")
        errors = self.validator.validate_artifact(unproven_confirmation)
        self.assertTrue(any("requires a confirmation_record" in error for error in errors))

        confirmed = dict(
            gate,
            confirmation="Confirmed",
            confirmation_record={
                "confirmed_by": "quality-owner",
                "confirmed_at": "2026-09-12T12:30:00+08:00",
                "scope": ["VAL-001@v1", "candidate:abc123"],
                "basis": ["AUTH-001@v1", "EVD-001@v1"],
            },
        )
        self.assertEqual(self.validator.validate_artifact(confirmed), [])

        malformed_confirmation = dict(
            confirmed,
            confirmation_record={
                "confirmed_by": "quality-owner",
                "confirmed_at": "yesterday",
                "scope": [],
                "basis": [""],
            },
        )
        errors = self.validator.validate_artifact(malformed_confirmation)
        self.assertTrue(any("confirmed_at" in error for error in errors))
        self.assertTrue(any("scope" in error for error in errors))
        self.assertTrue(any("basis" in error for error in errors))

    def test_rule_bound_gate_requires_complete_binding_and_ordered_targets(self) -> None:
        gate = {
            "protocol_version": "DEV-SUITE-8.1",
            "id": "GATE-002",
            "type": "validation-gate",
            "change": "CHG-001",
            "version": 1,
            "status": "Blocked",
            "confirmation": "Suggested",
            "confirmation_record": None,
            "owner": "validation-owner",
            "sources": ["VAL-001@v1"],
            "applies_to": {"target": "abc123", "environment": "test"},
            "rule_version": "policy-v1",
            "validation_targets": ["VAL-001@v1", "VAL-002@v1"],
            "run_refs": [],
            "evidence_refs": [],
            "defect_refs": [],
            "target_results": [
                {"target_ref": "VAL-001@v1", "result": "Blocked", "evidence_refs": [], "unmet_conditions": []},
                {"target_ref": "VAL-002@v1", "result": "Blocked", "evidence_refs": [], "unmet_conditions": []},
            ],
            "execution_summary": {
                "selected": 2, "executed": 0, "passed": 0, "failed": 0,
                "blocked": 2, "skipped": 0, "not_run": 0,
            },
            "missing_or_expired": [],
            "failures": [],
            "quarantined_or_skipped": [],
            "unverified_scope": ["VAL-001@v1", "VAL-002@v1"],
            "risk_acceptances": [],
            "reason": "candidate rule binding is incomplete",
            "invalidation_conditions": [],
            "revalidation_conditions": [],
            "next_responsibility": "dev-spec",
            "handoff_refs": [],
            "risks": [],
            "evidence": [],
            "updated_at": "2026-09-12T12:00:00+08:00",
            "rule_increment_ref": "RULEINC-001@v1",
            "candidate": {"id": "build-001", "version": "candidate-v1"},
            "base": {"repository": "example/project", "commit": "a" * 40, "rule_library_version": "rules-v3"},
            "rule_entry_scope": [{"rule_id": "RULE-017", "version": 2, "operation": "modify"}],
        }
        self.assertEqual(self.validator.validate_artifact(gate), [])

        partial = dict(gate)
        partial.pop("rule_entry_scope")
        errors = self.validator.validate_artifact(partial)
        self.assertTrue(errors)

        swapped = dict(gate)
        swapped["validation_targets"] = ["VAL-002@v1", "VAL-001@v1"]
        errors = self.validator.validate_artifact(swapped)
        self.assertTrue(errors)

    def test_ordinary_8_x_gate_targets_are_order_compatible(self) -> None:
        gate = {
            "protocol_version": "DEV-SUITE-8.1",
            "id": "GATE-ORDINARY",
            "type": "validation-gate",
            "change": "CHG-001",
            "version": 1,
            "status": "Pass",
            "confirmation": "Suggested",
            "confirmation_record": None,
            "owner": "validation-owner",
            "sources": ["VAL-001@v1", "VAL-002@v1", "RUN-001@v1", "EVD-001@v1", "EVD-002@v1"],
            "applies_to": {"target": "abc123", "environment": "test"},
            "rule_version": "policy-v1",
            "validation_targets": ["VAL-001@v1", "VAL-002@v1"],
            "run_refs": ["RUN-001@v1"],
            "evidence_refs": ["EVD-001@v1", "EVD-002@v1"],
            "defect_refs": [],
            "target_results": [
                {"target_ref": "VAL-001@v1", "result": "Pass", "evidence_refs": ["EVD-001@v1"], "unmet_conditions": []},
                {"target_ref": "VAL-002@v1", "result": "Pass", "evidence_refs": ["EVD-002@v1"], "unmet_conditions": []},
            ],
            "execution_summary": {
                "selected": 2, "executed": 2, "passed": 2, "failed": 0,
                "blocked": 0, "skipped": 0, "not_run": 0,
            },
            "missing_or_expired": [],
            "failures": [],
            "quarantined_or_skipped": [],
            "unverified_scope": [],
            "risk_acceptances": [],
            "reason": "all required targets have valid evidence",
            "invalidation_conditions": [],
            "revalidation_conditions": [],
            "next_responsibility": "dev-orch",
            "handoff_refs": [],
            "risks": [],
            "evidence": ["EVD-001@v1", "EVD-002@v1"],
            "updated_at": "2026-09-12T12:00:00+08:00",
        }
        self.assertEqual(self.validator.validate_artifact(gate), [])
        gate["target_results"].reverse()
        self.assertEqual(self.validator.validate_artifact(gate), [])
        for results in (gate["target_results"][:1], [gate["target_results"][0]] * 2):
            with self.subTest(results=results):
                self.assertTrue(self.validator.validate_artifact(dict(gate, target_results=results)))

    def test_7_x_gate_contract_remains_compatible(self) -> None:
        gate = {
            "protocol_version": "DEV-SUITE-7.1",
            "id": "GATE-LEGACY",
            "type": "validation-gate",
            "change": "CHG-001",
            "version": 1,
            "status": "Blocked",
            "confirmation": "Suggested",
            "owner": "validation-owner",
            "sources": ["VAL-001@v1"],
            "applies_to": {"target": "legacy", "environment": "test"},
            "rule_version": "legacy-policy",
            "validation_targets": ["VAL-001@v1"],
            "evidence_refs": [],
            "missing_or_expired": ["EVD-001"],
            "failures": [],
            "reason": "evidence missing",
            "invalidation_conditions": [],
            "risks": [],
            "evidence": [],
            "updated_at": "2026-09-12T12:00:00+08:00",
        }
        self.assertEqual(self.validator.validate_artifact(gate), [])

    def test_junit_normalizer_preserves_failure_and_skip(self) -> None:
        junit = """<testsuite name="sample" tests="3" failures="1" skipped="1">
          <testcase classname="A" name="passes" time="0.1" />
          <testcase classname="A" name="fails" time="0.2"><failure message="boom">trace</failure></testcase>
          <testcase classname="A" name="skips" time="0"><skipped message="not applicable" /></testcase>
        </testsuite>"""
        path = Path("memory-report.xml")
        root = self.normalizer.ET.fromstring(junit)
        with patch.object(self.normalizer.ET, "parse", return_value=self.normalizer.ET.ElementTree(root)):
            result = self.normalizer.normalize_junit(path, "RUN-001")
        self.assertEqual(result["totals"]["tests"], 3)
        self.assertEqual(result["totals"]["passed"], 1)
        self.assertEqual(result["totals"]["failed"], 1)
        self.assertEqual(result["totals"]["skipped"], 1)
        self.assertIn("boom", next(case for case in result["cases"] if case["name"] == "fails")["detail"])


if __name__ == "__main__":
    unittest.main()
