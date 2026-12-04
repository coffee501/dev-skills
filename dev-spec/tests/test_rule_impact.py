from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module():
    path = ROOT / "scripts" / "validate_rule_impact.py"
    spec = importlib.util.spec_from_file_location("rule_impact", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RuleImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validator = load_module()

    def notice(self):
        return {
            "protocol_version": "DEV-SUITE-8.1", "id": "HOF-001", "type": "handoff",
            "change": "CHG-001", "version": 1, "status": "Prepared", "owner": "spec-owner",
            "from": "dev-spec", "to": "dev-orch", "reason": "rule increment merged",
            "sources": ["RULEINC-001@v1"], "inputs": ["RULE-017@v2"],
            "preserved_behavior": ["RULE-018@v1"],
            "decisions": [], "unresolved": [],
            "invalidated": ["TC-001@v1", "GATE-001@v1"],
            "expected_outputs": ["TC successor", "GATE successor"],
            "entry_conditions": ["identify known consumers"],
            "applies_to": {"target": "project-spec", "environment": "repository"},
            "risks": [], "evidence": [], "updated_at": "2026-01-01T00:00:00+08:00",
            "known_consumers": ["TC-001@v1"],
            "unknown_consumer_boundaries": ["external consumers not indexed by repository"],
        }

    def test_prepared_notice_with_explicit_boundary_is_accepted(self):
        self.assertEqual(self.validator.validate_impact(self.notice(), "RULEINC-001@v1"), [])

    def test_notice_must_remain_prepared_and_disclose_unknown_boundaries(self):
        notice = self.notice()
        notice["status"] = "Accepted"
        errors = self.validator.validate_impact(notice)
        self.assertTrue(any("Prepared" in error for error in errors), errors)
        notice = self.notice()
        notice["unknown_consumer_boundaries"] = []
        errors = self.validator.validate_impact(notice)
        self.assertTrue(any("unknown consumer" in error for error in errors), errors)

    def test_notice_requires_merged_increment_and_reassessment_outputs(self):
        notice = self.notice()
        notice["sources"] = ["CHG-001@v1"]
        errors = self.validator.validate_impact(notice)
        self.assertTrue(any("RULEINC" in error for error in errors), errors)
        notice = self.notice()
        notice["invalidated"] = []
        errors = self.validator.validate_impact(notice)
        self.assertTrue(any("invalidated" in error for error in errors), errors)
        notice = self.notice()
        notice["expected_outputs"] = []
        errors = self.validator.validate_impact(notice)
        self.assertTrue(any("expected_outputs" in error for error in errors), errors)

    def test_explicit_assessment_allows_empty_invalidated_with_basis(self):
        for status in ("NoKnownImpact", "Unknown"):
            with self.subTest(status=status):
                notice = self.notice()
                notice["invalidated"] = []
                notice["impact_assessment"] = {
                    "status": status,
                    "scope": ["indexed project consumers"],
                    "basis": ["consumer inventory review"],
                }
                self.assertEqual(self.validator.validate_impact(notice, "RULEINC-001@v1"), [])

    def test_assessment_requires_consistent_candidates_and_documented_basis(self):
        notice = self.notice()
        notice["impact_assessment"] = {"status": "NoKnownImpact", "scope": [], "basis": []}
        errors = self.validator.validate_impact(notice)
        for token in ("NoKnownImpact", "scope", "basis"):
            self.assertTrue(any(token in error for error in errors), errors)
        notice["invalidated"] = []
        notice["impact_assessment"] = {
            "status": "NeedsReassessment", "scope": ["repository"], "basis": ["inventory"]
        }
        errors = self.validator.validate_impact(notice)
        self.assertTrue(any("NeedsReassessment" in error for error in errors), errors)
        notice["impact_assessment"]["status"] = "Invented"
        errors = self.validator.validate_impact(notice)
        self.assertTrue(any("impact_assessment.status" in error for error in errors), errors)

    def test_unknown_assessment_still_requires_boundary_and_next_action(self):
        notice = self.notice()
        notice["invalidated"] = []
        notice["impact_assessment"] = {"status": "Unknown", "scope": ["repository"], "basis": ["inventory"]}
        notice["unknown_consumer_boundaries"] = []
        notice["expected_outputs"] = []
        errors = self.validator.validate_impact(notice)
        self.assertTrue(any("unknown consumer" in error for error in errors), errors)
        self.assertTrue(any("expected_outputs" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
