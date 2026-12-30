from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path


IMPL_ROOT = Path(__file__).resolve().parents[1]


def load_validator():
    path = IMPL_ROOT / "scripts" / "validate_implementation_artifact.py"
    spec = importlib.util.spec_from_file_location("validate_implementation_artifact", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class DevImplContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_validator()

    def test_execution_safety_and_handoff_guides_are_reachable(self) -> None:
        skill = (IMPL_ROOT / "SKILL.md").read_text("utf8")
        links = {Path(link) for link in re.findall(r"\]\(([^)#]+)", skill)}
        for target in (
            "references/implementation-unit.md", "references/execution-safety.md", "references/outline.md",
            "references/review-checklist.md", "../dev-orch/references/rule-impact.md",
            "references/coding-guidelines.md",
        ):
            with self.subTest(target=target):
                self.assertIn(Path(target), links)
                self.assertTrue((IMPL_ROOT / target).is_file())
        self.assertIn("scripts/validate_implementation_artifact.py", skill)
        self.assertNotIn("delivery-template.md", skill)
        self.assertFalse((IMPL_ROOT / "references/delivery-template.md").exists())

    def test_unit_contract_covers_design_review_and_candidate_handoffs(self) -> None:
        model = (IMPL_ROOT / "references/implementation-unit.md").read_text("utf8")
        for item in ("IMP", "BUILD", "DET", "DDEC", "REV", "HOF", "dev-cr",
                     "dev-fia", "FIA", "base", "head", "NeedsReview"):
            with self.subTest(item=item):
                self.assertIn(item, model)
        fields = set(re.findall(r"[a-z][a-z_]*", model))
        for kind, rule in self.validator.RULES.items():
            with self.subTest(kind=kind):
                self.assertFalse(rule["required"] - fields)
        self.assertFalse(self.validator.IMPLEMENTATION_KINDS - set(re.findall(r"[a-z][a-z-]*", model)))

    def implementation_record(self):
        return {
            "protocol_version": "DEV-SUITE-8.0", "id": "IMP-001", "type": "implementation",
            "change": "CHG-001", "version": 1, "kind": "code", "status": "Reviewed",
            "owner": "implementation-owner", "sources": ["DDEC-001@v1"], "applies_to": ["service"],
            "risks": [], "evidence": ["commit:abc"], "updated_at": "2026-09-12T12:00:00+08:00",
            "scope": ["service"], "preserved_behavior": [], "changes": ["implemented feature"],
            "dependencies": [], "verification": ["BUILD-001@v1"], "rollback": ["revert commit"],
            "deviations": [], "review_refs": [],
        }

    def test_implementation_review_state_requires_review_reference(self) -> None:
        artifact = self.implementation_record()
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("requires review_refs" in error for error in errors))
        artifact["review_refs"] = ["REV-001@v1"]
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        for kind in ("code", "config", "contract", "migration"):
            with self.subTest(kind=kind):
                record = dict(artifact, kind=kind, review_refs=[{"ref": "REV-001@v1", "note": None}])
                self.assertEqual(self.validator.validate_artifact(record), [])
        self.assertTrue(self.validator.validate_artifact(dict(artifact, kind="product")))
        for refs in ([" "], [None], ["REV-001@v1", {}], {"id": " "},
                     [{"note": "pending"}], [{"ref": "", "note": "pending"}]):
            for status in ("Reviewed", "Integrated"):
                with self.subTest(refs=refs, status=status):
                    self.assertTrue(self.validator.validate_artifact(dict(artifact, status=status, review_refs=refs)))

    def test_completion_requires_substantive_fields_only_after_implementation(self):
        artifact = self.implementation_record()
        for status in ("Implemented", "Reviewed", "Integrated"):
            record = dict(artifact, status=status, review_refs=[{"url": "https://example.org/reviews/7"}])
            self.assertEqual(self.validator.validate_artifact(record), [])
            for field in ("sources", "scope", "changes", "verification", "evidence"):
                with self.subTest(status=status, field=field):
                    invalid = dict(record, **{field: []})
                    self.assertTrue(any(field in e for e in self.validator.validate_artifact(invalid)))
        for status in ("Planned", "InProgress", "Blocked"):
            draft = dict(artifact, status=status, review_refs=[], changes=[], verification=[], evidence=[])
            self.assertEqual(self.validator.validate_artifact(draft), [])

    def test_test_automation_requires_spec_source(self) -> None:
        artifact = {
            "protocol_version": "DEV-SUITE-8.0", "id": "IMP-002", "type": "implementation",
            "change": "CHG-001", "version": 1, "kind": "test-automation", "status": "Implemented",
            "owner": "implementation-owner", "sources": ["REQ-001@v1"], "applies_to": ["tests"],
            "risks": [], "evidence": ["commit:def"], "updated_at": "2026-09-12T12:00:00+08:00",
            "scope": ["tests"], "preserved_behavior": [], "changes": ["added test"],
            "dependencies": [], "verification": ["BUILD-002@v1"], "rollback": ["revert commit"],
            "deviations": [], "review_refs": [],
        }
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("requires a versioned TC or AUT source" in error for error in errors))
        artifact["sources"] = ["TC-001@v2", "AUT-001@v1"]
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        for source in ("AUT-", "AUT-001", "TC-001@", "AUT-@v1", "AUT-001@ ", "AUT-001@v", "AUT-001@sha256:"):
            with self.subTest(source=source):
                errors = self.validator.validate_artifact(dict(artifact, sources=[source]))
                self.assertTrue(any("requires a versioned TC or AUT source" in error for error in errors), errors)
        for source in ("TC-001@v2", "AUT-001@1.2.0", "AUT-001@sha256:abc123"):
            with self.subTest(source=source):
                self.assertEqual(self.validator.validate_artifact(dict(artifact, sources=[source])), [])

    def test_passed_build_requires_successful_commands(self) -> None:
        artifact = {
            "protocol_version": "DEV-SUITE-8.0", "id": "BUILD-001", "type": "local-check-batch",
            "change": "CHG-001", "version": 1, "status": "Passed", "owner": "implementation-owner",
            "sources": ["IMP-001@v1"], "applies_to": ["candidate:abc"], "risks": [],
            "evidence": ["log:build-001"], "updated_at": "2026-09-12T12:00:00+08:00",
            "implementation": ["IMP-001@v1"], "candidate_version": "abc", "workspace": {"repository": "repo"},
            "dependencies": {"digest": "sha256:x"}, "environment": {"runtime": "python"},
            "commands": [{"command": "test", "exit_code": 1}], "artifacts": [], "limitations": [],
        }
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("exit_code to be 0" in error for error in errors))
        artifact["commands"][0]["exit_code"] = 0
        self.assertEqual(self.validator.validate_artifact(artifact), [])
        for count in (0, -1, True, "1", None, 1):
            with self.subTest(executed_tests=count):
                command = dict(artifact["commands"][0], executed_tests=count)
                record = dict(artifact, commands=[{"command": "compile", "exit_code": 0}, command])
                errors = self.validator.validate_artifact(record)
                self.assertEqual(bool(errors), type(count) is not int or count <= 0)
                self.assertEqual(self.validator.validate_artifact(dict(record, status="Blocked")), [])
        for code in (False, 0.0, "0", None):
            with self.subTest(code=code):
                item = {"command": "test", "exit_code": code}
                self.assertTrue(self.validator.validate_artifact(dict(artifact, commands=[item])))
        for field, invalid in (("implementation", [" "]), ("candidate_version", "  "),
                               ("commands", [{"command": " ", "exit_code": 0}])):
            self.assertTrue(self.validator.validate_artifact(dict(artifact, **{field: invalid})))


if __name__ == "__main__":
    unittest.main()
