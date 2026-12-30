from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path


TEST_ROOT = Path(__file__).resolve().parents[1]


def load_validator():
    path = TEST_ROOT / "scripts" / "validate_test_artifact.py"
    spec = importlib.util.spec_from_file_location("validate_test_artifact", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class DevTestContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_validator()

    def test_design_and_change_guides_are_reachable(self) -> None:
        skill = (TEST_ROOT / "SKILL.md").read_text("utf8")
        links = {Path(link) for link in re.findall(r"\]\(([^)#]+)", skill)}
        for target in (
            "references/coverage-model.md", "references/test-case-model.md", "references/delivery.md",
            "references/compatibility-regression.md", "references/review-checklist.md",
            "references/output-contracts.md", "../dev-orch/references/document-header.md",
        ):
            with self.subTest(target=target):
                self.assertIn(Path(target), links)
                self.assertTrue((TEST_ROOT / target).is_file())
        for token in ("scripts/validate_test_artifact.py", "FIA", "G1", "dev-dsn", "rule_coverage"):
            self.assertIn(token, skill)

    def test_regression_inputs_include_local_and_architecture_decisions(self) -> None:
        references = TEST_ROOT / "references"
        for name, tokens in {
            "delivery.md": {"G1", "G2", "G3", "dev-dsn", "HOF", "REQ", "TC"},
            "compatibility-regression.md": {"REQ-CHG", "DET", "DDEC", "DEC", "MOD", "FLOW", "NeedsReview"},
        }.items():
            with self.subTest(guide=name):
                guide = (references / name).read_text("utf8")
                self.assertFalse({token for token in tokens if token not in guide})

    def test_output_contract_documents_all_required_fields(self) -> None:
        contract = (TEST_ROOT / "references/output-contracts.md").read_text("utf8")
        fields = set(re.findall(r"[a-z][a-z_]*", contract))
        for kind, rule in self.validator.RULES.items():
            with self.subTest(kind=kind):
                self.assertIn(kind, contract)
                self.assertFalse(rule["required"] - fields)

    def test_all_owned_test_artifact_types_are_validated(self) -> None:
        expected = {
            "test-scenario", "test-case", "test-data-partition", "test-data-set",
            "test-environment", "test-condition", "automation-spec",
        }
        self.assertEqual(set(self.validator.RULES), expected)
        prefixes = {rule["prefix"] for rule in self.validator.RULES.values()}
        self.assertEqual(prefixes, {"TSC-", "TC-", "TDP-", "TD-", "TENV-", "TCOND-", "AUT-"})

    def test_ready_supporting_artifacts_require_executable_content(self) -> None:
        samples = {
            "test-scenario": ("TSC-001", {
                "name": "reject invalid state", "traceability": [], "risk_refs": [], "preconditions": [],
                "triggers": [], "participants": [], "input_classes": [], "expected_outcomes": [],
                "oracle_refs": [], "state_and_data_effects": [], "target_layers": [], "priority": "High",
                "test_case_refs": [],
            }, "traceability"),
            "test-data-partition": ("TDP-001", {
                "name": "size boundaries", "traceability": [], "dimension": "", "classes": [],
                "boundaries": [], "constraints": [], "sensitivity": [], "generation": [], "cleanup": [],
                "test_case_refs": [],
            }, "classes"),
            "test-data-set": ("TD-001", {
                "name": "minimum fixture", "partition_refs": [], "data_definition": [], "generation": [],
                "constraints": [], "sensitivity": [], "isolation": [], "cleanup": [], "test_case_refs": [],
            }, "data_definition"),
            "test-environment": ("TENV-001", {
                "name": "integration", "topology": [], "component_versions": [], "contract_versions": [],
                "configuration_refs": [], "dependency_refs": [], "data_refs": [], "isolation": [],
                "reset": [], "limitations": [],
            }, "topology"),
            "test-condition": ("TCOND-001", {
                "name": "dependency timeout", "condition_type": "", "setup": [], "trigger": [],
                "observation": [], "reset": [], "dependency_refs": [], "test_case_refs": [],
            }, "condition_type"),
        }
        for artifact_type, (artifact_id, fields, missing_field) in samples.items():
            with self.subTest(artifact_type=artifact_type):
                artifact = {
                    "protocol_version": "DEV-SUITE-8.0", "id": artifact_id, "type": artifact_type,
                    "change": "CHG-001", "version": 1, "status": "Ready", "owner": "test-owner",
                    "sources": ["AC-001@v1"], "applies_to": ["candidate-family"], "risks": [],
                    "evidence": [], "updated_at": "2026-09-12T12:00:00+08:00", **fields,
                }
                errors = self.validator.validate_artifact(artifact)
                self.assertTrue(any(missing_field in error for error in errors), errors)

    def ready_case(self):
        return {
            "protocol_version": "DEV-SUITE-8.0", "id": "TC-001", "type": "test-case",
            "change": "CHG-001", "version": 1, "status": "Ready", "owner": "test-owner",
            "sources": ["AC-001@v1"], "applies_to": ["candidate-family"], "risks": [],
            "evidence": [], "updated_at": "2026-09-12T12:00:00+08:00", "name": "reject invalid input",
            "traceability": ["TSC-001@v1", "AC-001@v1"], "priority": "High", "preconditions": [],
            "data_refs": ["TD-001@v1"], "steps": ["submit invalid input"],
            "expected_results": ["stable rejection"], "oracle_refs": ["AC-001@v1"], "cleanup": [],
            "execution_method": "Manual", "automation_refs": [],
        }

    def test_ready_test_case_requires_execution_oracle(self) -> None:
        artifact = self.ready_case()
        errors = self.validator.validate_artifact(dict(artifact, oracle_refs=[]))
        self.assertTrue(any("requires oracle_refs" in error for error in errors))
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        structured = dict(
            artifact,
            traceability=[{"ref": "AC-001@v1", "note": None}],
            steps=[{"action": "submit invalid input"}],
            expected_results=[{"outcome": "stable rejection"}],
            oracle_refs=[{"ref": "AC-001@v1"}],
        )
        self.assertEqual(self.validator.validate_artifact(structured), [])
        for status in ("Draft", "NeedsReview"):
            incomplete = dict(structured, status=status, oracle_refs=[])
            self.assertEqual(self.validator.validate_artifact(incomplete), [])
            self.assertTrue(self.validator.validate_artifact(dict(incomplete, status="Ready")))
        for field in ("steps", "expected_results", "oracle_refs", "traceability"):
            for empty in ("  ", [None], [{}], [{"ref": " "}], ["value", " "]):
                with self.subTest(field=field, empty=empty):
                    self.assertTrue(self.validator.validate_artifact(dict(artifact, **{field: empty})))
        for result in (0, False):
            case = dict(artifact, expected_results=[{"value": result, "note": None}])
            self.assertEqual(self.validator.validate_artifact(case), [])
            self.assertTrue(self.validator.validate_artifact(dict(artifact, oracle_refs=[result])))

    def test_explicit_empty_results_are_distinct_from_missing_assertions(self) -> None:
        case = self.ready_case()
        for value in (None, "", [], {}, [None, ""]):
            with self.subTest(value=value):
                valid = dict(case, expected_results=[{"value": value}])
                self.assertEqual(self.validator.validate_artifact(valid), [])
                self.assertTrue(self.validator.validate_artifact(dict(case, expected_results=[value])))
                self.assertTrue(self.validator.validate_artifact(dict(case, oracle_refs=[{"value": value}])))

    def test_ready_case_requires_actions_not_notes_and_allows_stateless_calls(self) -> None:
        case = dict(self.ready_case(), data_refs=[], steps=[{"operation": "parse empty string"}])
        self.assertEqual(self.validator.validate_artifact(case), [])
        for field in ("steps", "traceability", "expected_results", "oracle_refs", "automation_refs"):
            for item in ({"note": "pending"}, {"ref": "", "comment": "missing"}):
                with self.subTest(field=field, item=item):
                    invalid = dict(case, **{field: [item]})
                    self.assertTrue(self.validator.validate_artifact(invalid))
        for field in ("name", "preconditions", "data_refs", "cleanup", "automation_refs"):
            for value in (None, False, " "):
                with self.subTest(field=field, value=value):
                    self.assertTrue(self.validator.validate_artifact(dict(case, **{field: value})))

    def test_invalid_enum_types_return_validation_errors(self) -> None:
        for field in ("type", "status", "priority", "execution_method", "protocol_version"):
            for value in ([], {}):
                with self.subTest(field=field, value=value):
                    self.assertTrue(self.validator.validate_artifact(dict(self.ready_case(), **{field: value})))

    def test_automated_case_requires_automation_reference(self) -> None:
        artifact = {
            "protocol_version": "DEV-SUITE-8.0", "id": "TC-002", "type": "test-case",
            "change": "CHG-001", "version": 1, "status": "Draft", "owner": "test-owner",
            "sources": ["AC-001@v1"], "applies_to": ["candidate-family"], "risks": [],
            "evidence": [], "updated_at": "2026-09-12T12:00:00+08:00", "name": "automated behavior",
            "traceability": ["TSC-001@v1"], "priority": "Medium", "preconditions": [],
            "data_refs": [], "steps": [], "expected_results": [], "oracle_refs": [], "cleanup": [],
            "execution_method": "Automated", "automation_refs": [],
        }
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("requires automation_refs" in error for error in errors))
        artifact["automation_refs"] = ["AUT-001@v1"]
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        for refs in (["  "], [None], ["AUT-001@v1", {}], [False], [{"note": "pending"}]):
            self.assertTrue(self.validator.validate_artifact(dict(artifact, automation_refs=refs)))

    def test_ready_automation_spec_requires_implementation_inputs(self) -> None:
        artifact = {
            "protocol_version": "DEV-SUITE-8.0", "id": "AUT-001", "type": "automation-spec",
            "change": "CHG-001", "version": 1, "status": "Ready", "owner": "test-owner",
            "sources": ["TC-001@v1"], "applies_to": ["candidate-family"], "risks": [],
            "evidence": [], "updated_at": "2026-09-12T12:00:00+08:00",
            "test_case_refs": ["TC-001@v1"], "target_layer": "component", "data_setup": ["fixture"],
            "dependencies": [], "assertions": ["observable result"], "entrypoint": "tests/component",
            "triggers": ["pull request"], "isolation": ["transaction rollback"], "stability": {},
        }
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("requires stability" in error for error in errors))
        artifact["stability"] = {"retry": "none", "time_control": "fake clock"}
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        self.assertEqual(self.validator.validate_artifact(dict(artifact, assertions=[{"expected": []}])), [])
        self.assertTrue(self.validator.validate_artifact(dict(artifact, assertions=[{"note": "pending"}])))
        for scalar in (0, False):
            invalid = dict(artifact, stability=scalar)
            self.assertTrue(any("requires stability" in e for e in self.validator.validate_artifact(invalid)))
        self.assertEqual(self.validator.validate_artifact(dict(artifact, stability={"max_retries": 0})), [])
        for field in ("triggers", "isolation"):
            with self.subTest(field=field):
                incomplete = dict(artifact, **{field: []})
                errors = self.validator.validate_artifact(incomplete)
                self.assertTrue(any(f"requires {field}" in error for error in errors), errors)
                incomplete["status"] = "Draft"
                self.assertEqual(self.validator.validate_artifact(incomplete), [])


if __name__ == "__main__":
    unittest.main()
