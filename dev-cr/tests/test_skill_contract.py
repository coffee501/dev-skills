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
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        cls.manifest = (ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")
        cls.validator = load_module("dev_cr_validator", ROOT / "scripts" / "validate_review_artifact.py")

    def test_review_and_recheck_inputs_are_documented(self) -> None:
        for guide, inputs in {
            "review-checklist.md": {"DET", "DDEC", "DEC", "IMP", "TC", "AC"},
            "re-review.md": {"IMP", "BUILD", "REV", "base", "head"},
        }.items():
            with self.subTest(guide=guide):
                text = (ROOT / "references" / guide).read_text("utf8")
                self.assertFalse(inputs - set(re.findall(r"[A-Za-z]+", text)))
        for handoff in ("dev-fia", "dev-val", "dev-impl", "HOF"):
            self.assertIn(handoff, self.skill)

    def test_review_contract_covers_validator_fields_and_independence(self) -> None:
        guide = (ROOT / "references/output-contracts.md").read_text("utf8")
        fields = set(re.findall(r"[a-z][a-z_]*", guide))
        self.assertFalse((self.validator.REQUIRED | self.validator.REQUIRED_8_0) - fields)
        self.assertFalse({state for state in self.validator.INDEPENDENCE_STATUSES if state not in guide})

    def test_frontmatter_and_policy(self) -> None:
        match = re.match(r"\A---\n(?P<body>.*?)\n---\n", self.skill, re.DOTALL)
        self.assertIsNotNone(match)
        self.assertEqual(sorted(re.findall(r"(?m)^([A-Za-z0-9_-]+):", match.group("body"))), ["description", "name"])
        self.assertIn("name: dev-cr", match.group("body"))
        self.assertRegex(match.group("body"), r"(?m)^description:[ \t]*\S")
        self.assertIn("$dev-cr", self.manifest)
        for field in ("display_name", "short_description"):
            self.assertRegex(self.manifest, rf"(?m)^[ \t]*{field}:[ \t]*\S")
        self.assertRegex(self.manifest, r"allow_implicit_invocation:\s*true")

    def test_required_contracts_and_links(self) -> None:
        links = {Path(link) for link in re.findall(r"\]\(([^)#]+)", self.skill)}
        for name in ("review-model.md", "review-checklist.md", "re-review.md", "output-contracts.md", "outline.md"):
            self.assertIn(Path("references") / name, links)
        self.assertIn(Path("../dev-orch/references/complexity-governance.md"), links)
        self.assertIn("scripts/validate_review_artifact.py", self.skill)
        pattern = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)")
        for path in ROOT.rglob("*.md"):
            for target in pattern.findall(path.read_text(encoding="utf-8")):
                resolved = (path.parent / target).resolve()
                self.assertTrue(resolved.exists(), f"broken link: {path} -> {target}")
                self.assertTrue(resolved.is_relative_to(ROOT) or resolved.is_relative_to(SUITE / "dev-orch"))

    def test_behavior_cases(self) -> None:
        document = json.loads((ROOT / "tests" / "behavior-cases.json").read_text(encoding="utf-8"))
        self.assertEqual(document["schema_version"], 1)
        case_ids = {case["id"] for case in document["cases"]}
        self.assertEqual(len(case_ids), len(document["cases"]))
        self.assertTrue({
            "complete-change-approved", "unknown-base-head-blocked", "re-review-changed-head",
            "breaking-contract-change", "migration-without-recovery", "test-weakening",
            "negative-style-only", "external-review-import",
            "planned-implementation-omitted", "implementation-deviates-from-design",
            "speculative-abstraction", "mechanical-implementation-fragmentation",
        }.issubset(case_ids))
        for case in document["cases"]:
            self.assertTrue(case["expected_invariants"])
            self.assertTrue(case["forbidden_outcomes"])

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
        structured = dict(
            review,
            files_reviewed=[{"path": "service.py", "note": None}],
            evidence=[{"locator": "diff://a..b"}],
        )
        self.assertEqual(self.validator.validate_artifact(structured), [])
        self.assertTrue(self.validator.validate_artifact(dict(structured, evidence=[{"locator": " "}])))
        for field in ("files_reviewed", "evidence", "base", "head"):
            for empty in ("  ", [None], ["valid", " "], [{}], {"locator": ""}):
                with self.subTest(field=field, empty=empty):
                    self.assertTrue(self.validator.validate_artifact(dict(review, **{field: empty})))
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
            review = self.review({"id": "F-1", "severity": severity, "status": "Open",
                                  "finding_ref": {"locator": "review://findings/1"}})
            self.assertTrue(self.validator.validate_artifact(review))
            review["status"] = "ChangesRequested"
            self.assertEqual(self.validator.validate_artifact(review), [])
        self.assertEqual(self.validator.validate_artifact(self.review({"id": "F-1", "severity": "P2", "status": "Open"})), [])

    def test_final_blocking_findings_need_details_or_a_locator(self) -> None:
        bare = {"id": "F-1", "severity": "P1", "status": "Open"}
        detail = dict(bare, location="handler:8", trigger="empty batch", impact="unexpected write",
                      evidence=[{"path": "handler.py", "line": 8}], remediation="skip empty batches")
        for status in ("ChangesRequested", "Blocked"):
            review = dict(self.review(detail, "DEV-SUITE-8.1"), status=status,
                          blocking={"reason": "partial input", "exit_conditions": ["supply missing changes"]})
            self.assertEqual(self.validator.validate_artifact(review), [])
            for invalid in (bare, dict(bare, finding_ref={"note": "pending"}),
                            dict(detail, evidence=[]), dict(detail, trigger=" ")):
                with self.subTest(status=status, finding=invalid):
                    self.assertTrue(self.validator.validate_artifact(dict(review, findings=[invalid])))
            legacy = dict(review, protocol_version="DEV-SUITE-7.1", findings=[bare])
            self.assertEqual(self.validator.validate_artifact(legacy), [])

    def test_approval_needs_real_scope_evidence_and_no_blocking_limits(self) -> None:
        review = dict(self.review(None), findings=[], review_scope={"module": "engine"},
                      limitations=["fixtures only", {"blocking": False, "note": "offline"}])
        self.assertEqual(self.validator.validate_artifact(review), [])
        for field in ("review_scope", "evidence", "files_reviewed", "head", "base"):
            for invalid in ({}, [{"note": "pending"}], {"ref": "", "description": "pending"}):
                with self.subTest(field=field, invalid=invalid):
                    self.assertTrue(self.validator.validate_artifact(dict(review, **{field: invalid})))
        for limitations in ({"blocking": True}, None, "text", [None], [{"blocking": "false"}], [{"blocking": True}]):
            with self.subTest(limitations=limitations):
                self.assertTrue(self.validator.validate_artifact(dict(review, limitations=limitations)))

    def test_supersession_cannot_cycle_within_one_review(self) -> None:
        item = {"id": "A", "severity": "P1", "status": "Superseded", "superseded_by": "B",
                "resolution": {"reason": "replaced", "evidence": ["review://changes"]}}
        review = self.review(item)
        for target in ("B", "A", "REV-001@v1/A"):
            with self.subTest(target=target):
                review["findings"] = [item, dict(item, id="B", superseded_by=target)]
                self.assertTrue(self.validator.validate_artifact(review))
        review["findings"] = [item, dict(item, id="B", superseded_by="REV-001@v2/A")]
        self.assertEqual(self.validator.validate_artifact(review), [])

    def test_invalid_json_types_are_reported_as_validation_errors(self) -> None:
        review = dict(self.review(None), findings=[])
        for patch in ({"status": []}, {"protocol_version": {}}, {"independence": {"status": []}}):
            with self.subTest(patch=patch):
                self.assertTrue(self.validator.validate_artifact(dict(review, **patch)))

    def test_legacy_protocols_do_not_allow_unknown_finding_states(self) -> None:
        for protocol in ("DEV-SUITE-7.0", "DEV-SUITE-7.1", "DEV-SUITE-8.0", "DEV-SUITE-8.1"):
            with self.subTest(protocol=protocol):
                self.assertTrue(self.validator.validate_artifact(self.review({"id": "F-1", "severity": "P0", "status": "Banana"}, protocol)))


if __name__ == "__main__":
    unittest.main()
