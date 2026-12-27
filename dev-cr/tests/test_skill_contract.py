from __future__ import annotations

import importlib.util
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT.parent


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DevCrContractTests(unittest.TestCase):
    def test_workflow_precedes_supporting_rules(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text("utf8")
        self.assertLess(skill.index("## 执行评审流程"), skill.index("## 建立可信输入"))
        workflow = skill.split("## 执行", 1)[1].split("\n## ", 1)[0]
        for term in ('实际差异', '最小反例', '可达缺陷', '静态推演'):
            self.assertIn(term, workflow)

    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        cls.manifest = (ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")
        cls.validator = load_module("dev_cr_validator", ROOT / "scripts" / "validate_review_artifact.py")

    def test_routine_execution_and_reuse(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
        for term in ['独立核实', '一份验证交接', '局部建议直接']:
            self.assertIn(term, skill)

    def test_incremental_review_checks_design_and_carries_open_findings(self) -> None:
        checklist = (ROOT / "references/review-checklist.md").read_text("utf8")
        self.assertRegex(checklist, r"概要设计.*详细设计.*版本.*模块约束.*DET.*正文.*实际差异")
        self.assertRegex(checklist, r"版本不一致.*缺口.*依赖.*范围")
        review = (ROOT / "references/re-review.md").read_text("utf8")
        self.assertRegex(review, r"原号.*未决问题.*契约证据.*新候选")
        self.assertRegex(review, r"共享契约.*消费者.*回归")

    def test_review_is_independent_of_fia_recheck(self) -> None:
        handoff = next((line for line in self.skill.splitlines() if "dev-fia" in line), "")
        for term in ("并行", "实际差异", "新候选", "复审", "重核", "不替代"):
            self.assertIn(term, handoff)

    def test_frontmatter_and_policy(self) -> None:
        match = re.match(r"\A---\n(?P<body>.*?)\n---\n", self.skill, re.DOTALL)
        self.assertIsNotNone(match)
        self.assertEqual(sorted(re.findall(r"(?m)^([A-Za-z0-9_-]+):", match.group("body"))), ["description", "name"])
        self.assertIn("name: dev-cr", match.group("body"))
        for value in ("实际实现及变更", "正确、完整地落实", "实现质量与工程风险"):
            self.assertIn(value, match.group("body"))
        self.assertIn("$dev-cr", self.manifest)
        self.assertIn('display_name: "CR 实现审查"', self.manifest)
        self.assertIn("实际实现的正确性、完整性", self.manifest)
        self.assertRegex(self.manifest, r"allow_implicit_invocation:\s*true")

    def test_required_contracts_and_links(self) -> None:
        for name in ("review-model.md", "review-checklist.md", "re-review.md", "output-contracts.md", "outline.md"):
            self.assertTrue((ROOT / "references" / name).is_file())
        self.assertIn("references/outline.md", self.skill)
        for value in ("REV Approved", "共享协议不可用", "不自动调用其他 Skill", "复杂度与拆分治理", "validate_review_artifact.py"):
            self.assertIn(value, self.skill)
        pattern = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)")
        for path in ROOT.rglob("*.md"):
            for target in pattern.findall(path.read_text(encoding="utf-8")):
                resolved = (path.parent / target).resolve()
                self.assertTrue(resolved.exists(), f"broken link: {path} -> {target}")
                self.assertTrue(resolved.is_relative_to(ROOT) or resolved.is_relative_to(SUITE / "dev-orch"))

    def test_behavior_cases(self) -> None:
        document = json.loads((ROOT / "tests" / "behavior-cases.json").read_text(encoding="utf-8"))
        self.assertEqual(document["schema_version"], 1)
        self.assertGreaterEqual(len(document["cases"]), 12)
        case_ids = {case["id"] for case in document["cases"]}
        self.assertTrue({
            "planned-implementation-omitted", "implementation-deviates-from-design",
            "speculative-abstraction", "mechanical-implementation-fragmentation",
        }.issubset(case_ids))
        for case in document["cases"]:
            self.assertGreaterEqual(len(case["expected_invariants"]), 2)
            self.assertGreaterEqual(len(case["forbidden_outcomes"]), 1)

    def test_validator_cross_field_rules(self) -> None:
        review = {
            "protocol_version": "DEV-SUITE-7.0", "id": "REV-001", "type": "code-review",
            "change": "CHG-001", "version": 1, "status": "Approved", "owner": "reviewer",
            "sources": ["IMP-001@v1"], "applies_to": {"base": "a", "head": "b"}, "risks": [],
            "evidence": ["diff://a..b"], "updated_at": "2026-08-14T12:00:00+08:00",
            "review_scope": {"repository": "repo"}, "base": "a", "head": "b", "imp_refs": ["IMP-001@v1"],
            "build_refs": ["BUILD-001@v1"], "requirement_refs": ["AC-001@v1"], "design_refs": ["DDEC-001@v1"],
            "test_refs": ["TC-001@v1"], "files_reviewed": ["service.py"], "generated_or_external": [],
            "findings": [], "required_actions": [], "verification_requirements": ["targeted regression"],
            "limitations": [], "handoff_refs": ["HOF-001@v1"],
        }
        self.assertEqual(self.validator.validate_artifact(review), [])
        finding = {"id": "F-1", "severity": "P1", "status": "Open"}
        errors = self.validator.validate_artifact(dict(review, findings=[finding]))
        self.assertTrue(any("open P0/P1" in error for error in errors))
        errors = self.validator.validate_artifact(dict(review, status="ChangesRequested", findings=[]))
        self.assertTrue(any("requires an open P0/P1" in error for error in errors))

    def test_8_0_approved_review_requires_proven_independence(self) -> None:
        review = {
            "protocol_version": "DEV-SUITE-8.0", "id": "REV-800", "type": "code-review",
            "change": "CHG-800", "version": 1, "status": "Approved", "owner": "reviewer-agent",
            "sources": ["IMP-800@v1"], "applies_to": {"base": "a", "head": "b"}, "risks": [],
            "evidence": ["diff://a..b"], "updated_at": "2026-09-12T12:00:00+08:00",
            "review_scope": {"repository": "repo"}, "base": "a", "head": "b", "imp_refs": ["IMP-800@v1"],
            "build_refs": ["BUILD-800@v1"], "requirement_refs": ["AC-800@v1"], "design_refs": ["DDEC-800@v1"],
            "test_refs": ["TC-800@v1"], "files_reviewed": ["service.py"], "generated_or_external": [],
            "findings": [], "required_actions": [], "verification_requirements": ["targeted regression"],
            "limitations": [], "handoff_refs": ["HOF-800@v1"],
            "reviewer": {
                "identity": "reviewer-agent", "role": "implementation-reviewer", "execution_context": "review-run-800",
            },
            "implementation_actors": [{
                "identity": "implementation-agent", "role": "implementation-owner", "execution_context": "implementation-run-800",
            }],
            "independence": {
                "status": "Independent", "basis": ["agent-run://review-run-800"], "compensating_controls": [],
            },
        }
        self.assertEqual(self.validator.validate_artifact(review), [])

        same_reviewer = dict(review, implementation_actors=[{
            "identity": "reviewer-agent", "role": "implementation-owner", "execution_context": "implementation-run-800",
        }])
        self.assertTrue(any("reviewer identity distinct" in error for error in self.validator.validate_artifact(same_reviewer)))

        same_context = dict(review, implementation_actors=[{
            "identity": "implementation-agent", "role": "implementation-owner", "execution_context": "review-run-800",
        }])
        self.assertTrue(any("reviewer execution_context distinct" in error for error in self.validator.validate_artifact(same_context)))

        not_established = dict(review, independence={
            "status": "NotEstablished", "basis": ["review-log://800"], "compensating_controls": [],
        })
        self.assertTrue(any("requires established independence" in error for error in self.validator.validate_artifact(not_established)))

        no_controls = dict(review, independence={
            "status": "CompensatingControls", "basis": ["review-log://800"], "compensating_controls": [],
        })
        self.assertTrue(any("requires non-empty compensating_controls" in error for error in self.validator.validate_artifact(no_controls)))

        with_controls = dict(review, independence={
            "status": "CompensatingControls", "basis": ["review-log://800"],
            "compensating_controls": ["second-pass-from-clean-context", "mandatory-targeted-validation"],
        })
        self.assertEqual(self.validator.validate_artifact(with_controls), [])


class ReviewFindingValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_module("dev_cr_finding_validator", ROOT / "scripts" / "validate_review_artifact.py")

    def review(self, finding: object, protocol: str = "DEV-SUITE-8.0") -> dict:
        return {
            "protocol_version": protocol, "id": "REV-001", "type": "code-review",
            "change": "CHG-001", "version": 1, "status": "Approved", "owner": "reviewer",
            "sources": ["IMP-001@v1"], "applies_to": {"base": "a", "head": "b"}, "risks": [],
            "evidence": ["diff://a..b"], "updated_at": "2026-10-11T12:00:00+08:00",
            "review_scope": {"repository": "repo"}, "base": "a", "head": "b",
            "imp_refs": ["IMP-001@v1"], "build_refs": ["BUILD-001@v1"],
            "requirement_refs": [], "design_refs": [], "test_refs": [],
            "files_reviewed": ["service.py"], "generated_or_external": [], "findings": [finding],
            "required_actions": [], "verification_requirements": [], "limitations": [], "handoff_refs": [],
            "reviewer": {"identity": "reviewer", "role": "implementation-reviewer", "execution_context": "review-run"},
            "implementation_actors": [{"identity": "author", "role": "implementation-owner", "execution_context": "impl-run"}],
            "independence": {"status": "Independent", "basis": ["run://review"], "compensating_controls": []},
        }

    def acceptance(self, level: str = "project-risk-owner") -> dict:
        return {
            "accepted_by": "risk-owner", "authority": {"level": level, "evidence": ["approval://risk-owner"]},
            "scope": {"base": "a", "head": "b"}, "reason": "Bounded temporary exception",
            "compensating_controls": ["manual reconciliation"],
            "expires_at": "2026-10-12T12:00:00+08:00", "invalidates_when": ["candidate changes"],
            "evidence": ["approval://exception-1"],
        }

    def test_unknown_and_malformed_findings_cannot_bypass_approval(self) -> None:
        for finding in (
            "not an object", {"id": "F-1", "severity": "P0", "status": "Banana"},
            {"id": "F-1", "severity": "P9", "status": "Open"},
            {"id": "F-1", "severity": [], "status": {}},
            {"id": "F-1", "severity": "P0"},
            {"severity": "P0", "status": "Addressed"},
        ):
            with self.subTest(finding=finding):
                self.assertTrue(self.validator.validate_artifact(self.review(finding)))
        finding = {"id": "F-1", "severity": "P2", "status": "Open"}
        review = self.review(finding)
        review["findings"].append(dict(finding))
        self.assertTrue(any("duplicate finding" in error for error in self.validator.validate_artifact(review)))

    def test_closed_findings_require_reviewable_disposition(self) -> None:
        for status in ("Addressed", "Invalid", "Superseded"):
            finding = {"id": "F-1", "severity": "P0", "status": status}
            with self.subTest(status=status):
                self.assertTrue(self.validator.validate_artifact(self.review(finding)))
                finding["resolution"] = {"reason": "Reviewed corrected behavior", "evidence": ["diff://b", "test://b"]}
                if status == "Superseded":
                    self.assertTrue(self.validator.validate_artifact(self.review(finding)))
                    finding["superseded_by"] = "REV-002@v1/F-2"
                self.assertEqual(self.validator.validate_artifact(self.review(finding)), [])

    def test_risk_acceptance_requires_permission_scope_expiry_and_evidence(self) -> None:
        finding = {"id": "F-1", "severity": "P1", "status": "AcceptedRisk"}
        self.assertTrue(self.validator.validate_artifact(self.review(finding)))
        finding["risk_acceptance"] = self.acceptance()
        self.assertEqual(self.validator.validate_artifact(self.review(finding)), [])
        for field in self.acceptance():
            acceptance = self.acceptance()
            del acceptance[field]
            with self.subTest(missing=field):
                self.assertTrue(self.validator.validate_artifact(self.review(dict(finding, risk_acceptance=acceptance))))
        for patch in (
            {"scope": {"base": "a", "head": "other"}}, {"expires_at": "2026-10-10T12:00:00+08:00"},
            {"expires_at": "tomorrow"}, {"authority": {"level": "project-risk-owner", "evidence": []}},
            {"expires_at": "2026-02-30T12:00:00+08:00"},
            {"expires_at": "2026-10-11T04:00:00Z"},
            {"authority": {"level": "reviewer", "evidence": ["review://1"]}},
            {"authority": {"level": [], "evidence": ["approval://1"]}},
            {"invalidates_when": []}, {"evidence": []},
        ):
            with self.subTest(patch=patch):
                self.assertTrue(self.validator.validate_artifact(self.review(dict(finding, risk_acceptance=dict(self.acceptance(), **patch)))))

    def test_p0_requires_explicit_elevated_authority(self) -> None:
        finding = {"id": "F-1", "severity": "P0", "status": "AcceptedRisk", "risk_acceptance": self.acceptance()}
        self.assertTrue(self.validator.validate_artifact(self.review(finding)))
        finding["risk_acceptance"] = self.acceptance("elevated-risk-owner")
        self.assertEqual(self.validator.validate_artifact(self.review(finding)), [])
        finding["risk_acceptance"]["accepted_by"] = "reviewer"
        self.assertEqual(self.validator.validate_artifact(self.review(finding)), [])

    def test_p1_reviewer_with_explicit_risk_authority_can_accept(self) -> None:
        acceptance = dict(self.acceptance(), accepted_by="reviewer")
        finding = {"id": "F-1", "severity": "P1", "status": "AcceptedRisk", "risk_acceptance": acceptance}
        self.assertEqual(self.validator.validate_artifact(self.review(finding)), [])

    def test_open_high_severity_still_requires_changes(self) -> None:
        for severity in ("P0", "P1"):
            review = self.review({"id": "F-1", "severity": severity, "status": "Open"})
            self.assertTrue(self.validator.validate_artifact(review))
            review["status"] = "ChangesRequested"
            self.assertEqual(self.validator.validate_artifact(review), [])
        self.assertEqual(self.validator.validate_artifact(self.review({"id": "F-1", "severity": "P2", "status": "Open"})), [])

    def test_legacy_protocols_do_not_allow_unknown_finding_states(self) -> None:
        for protocol in ("DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            with self.subTest(protocol=protocol):
                self.assertTrue(self.validator.validate_artifact(self.review({"id": "F-1", "severity": "P0", "status": "Banana"}, protocol)))


if __name__ == "__main__":
    unittest.main()
