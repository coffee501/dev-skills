from __future__ import annotations

import importlib.util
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
    def test_workflow_precedes_supporting_rules(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text("utf8")
        self.assertLess(skill.index("## 执行实现流程"), skill.index("## 检查实现进入条件"))
        workflow = skill.split("## 执行", 1)[1].split("\n## ", 1)[0]
        for term in ('执行安全', '最小修改点', '回归证据', '编辑工具', '复跑'):
            self.assertIn(term, workflow)

    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_validator()

    def test_routine_execution_and_reuse(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
        for term in ['局部修改直接', '复用有效绑定', 'dev-cr 牵头']:
            self.assertIn(term, skill)

    def test_module_design_inputs_are_checked_per_imp(self) -> None:
        model = (IMPL_ROOT / "references/implementation-unit.md").read_text("utf8")
        inputs = model.split("## IMP 实现单元", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(inputs, r"按模块.*概要设计.*详细设计.*版本.*职责.*写入权.*共享契约")
        self.assertRegex(inputs, r"清单.*不能替代.*DET.*正文")
        self.assertRegex(inputs, r"版本不一致.*缺失.*只阻塞.*依赖.*IMP")
        self.assertRegex(inputs, r"增量.*复用.*契约证据.*未决问题.*原号")

    def test_fia_receives_candidate_evidence_without_delaying_product_work(self) -> None:
        skill = (IMPL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(skill, r"已授权的产品实现.*dev-fia.*初稿.*并行.*无需等待评审批准")
        model = (IMPL_ROOT / "references/implementation-unit.md").read_text(encoding="utf-8")
        handoff = model.split("## 实现交接输入", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(handoff, r"dev-fia.*base/head.*IMP/BUILD.*机器契约版本.*实际差异.*证据")
        self.assertRegex(handoff, r"契约文件未改.*消费方可见行为")
        decisions = handoff.replace("。", "\n")
        self.assertRegex(decisions, r"初稿.*对应候选.*FIA.*契约.*候选.*精确版本.*核对实际差异")
        self.assertRegex(decisions, r"无变化.*证据.*复用原文")
        self.assertRegex(decisions, r"已确认变化.*确认依据.*影响范围.*增量更新同一份文档")
        self.assertRegex(decisions, r"未确认的实现漂移.*不得反写为契约.*NeedsReview.*仅阻塞受影响范围")
        self.assertRegex(decisions, r"修订候选.*新版本.*实际差异.*重核")

    def test_skill_links_validator_and_uses_canonical_kinds(self) -> None:
        skill = (IMPL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        model = (IMPL_ROOT / "references" / "implementation-unit.md").read_text(encoding="utf-8")
        self.assertIn("scripts/validate_implementation_artifact.py", skill)
        self.assertIn("references/outline.md", skill)
        self.assertTrue((IMPL_ROOT / "references" / "outline.md").is_file())
        self.assertNotIn("delivery-template.md", skill)
        self.assertFalse((IMPL_ROOT / "references" / "delivery-template.md").exists())
        self.assertIn("code/config/contract/migration/test-automation", model)
        self.assertNotIn("kind=product", skill + model)

    def test_implementation_review_state_requires_review_reference(self) -> None:
        artifact = {
            "protocol_version": "DEV-SUITE-8.0", "id": "IMP-001", "type": "implementation",
            "change": "CHG-001", "version": 1, "kind": "code", "status": "Reviewed",
            "owner": "implementation-owner", "sources": ["DDEC-001@v1"], "applies_to": ["service"],
            "risks": [], "evidence": ["commit:abc"], "updated_at": "2026-09-12T12:00:00+08:00",
            "scope": ["service"], "preserved_behavior": [], "changes": ["implemented feature"],
            "dependencies": [], "verification": ["BUILD-001@v1"], "rollback": ["revert commit"],
            "deviations": [], "review_refs": [],
        }
        errors = self.validator.validate_artifact(artifact)
        self.assertTrue(any("requires review_refs" in error for error in errors))
        artifact["review_refs"] = ["REV-001@v1"]
        self.assertEqual(self.validator.validate_artifact(artifact), [])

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


if __name__ == "__main__":
    unittest.main()
