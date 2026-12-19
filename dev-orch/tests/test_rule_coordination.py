from copy import deepcopy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dev-orch/scripts"))
from check_rule_coordination import pending


class RuleCoordinationTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(candidate="git:a", scope="orders", assessments={
            role: dict(candidate="git:a", scope="orders", impact="Unchanged", basis=basis)
            for role, basis in [("dev-req", "REQ-1"), ("dev-impl", "diff:a"), ("dev-cr", "REV-1")]
        })

    def test_technical_change_needs_positive_evidence(self):
        self.assertEqual(pending(self.data), [])
        for value in ("", "   ", None):
            self.data["assessments"]["dev-impl"]["basis"] = value
            self.assertTrue(pending(self.data))

    def test_review_discovers_changed_filter(self):
        self.data["assessments"]["dev-cr"]["impact"] = "Changed"
        self.assertIn("dev-req", pending(self.data))
        for item in self.data["assessments"].values():
            item["impact"] = "Changed"
        self.assertEqual(pending(self.data), ["proposal", "binding", "merge", "propagation"])
        self.changed()
        self.assertEqual(pending(self.data), [])
        self.data["binding"]["candidate"] = "git:old"
        self.assertIn("binding", pending(self.data))

    def changed(self):
        for item in self.data["assessments"].values():
            item["impact"] = "Changed"
        common = dict(candidate="git:a", scope="orders",
                      base=dict(repository="orders", commit="a"*40, rule_library_version="v1"),
                      entry_scope=[dict(rule_id="RULE-1", version=1, operation="modify"),
                                   dict(rule_id="RULE-2", version=2, operation="add")])
        ref = "RULEINC-1@v1"
        self.data["proposal"] = dict(deepcopy(common), basis="proposal@v1")
        for step in ("binding", "merge"):
            self.data[step] = dict(deepcopy(common), basis=ref, rule_increment_ref=ref)
        self.data["propagation"] = dict(candidate="git:a", scope="orders", basis="HOF-1@v1",
                                        sources=[ref])

    def test_stale_or_missing_identity(self):
        for step, field, value in (
            ("binding", "rule_increment_ref", None), ("merge", "basis", "RULEINC-1@v2"),
            ("merge", "rule_increment_ref", "RULEINC-2@v1"),
            ("proposal", "base", None), ("propagation", "sources", ["RULEINC-1@v2"]),
            ("propagation", "sources", "RULEINC-1@v1"),
        ):
            with self.subTest(step=step, field=field):
                self.changed()
                self.data[step][field] = value
                self.assertTrue(pending(self.data))

    def test_exact_baseline_and_ordered_scope(self):
        self.changed()
        self.data["merge"]["base"]["commit"] = "b"*40
        self.assertTrue(pending(self.data))
        self.changed()
        self.data["binding"]["entry_scope"].reverse()
        self.assertTrue(pending(self.data))
        for bad in ([], [dict(rule_id="RULE-1", version=1, operation=[])], None):
            self.changed()
            for step in ("proposal", "binding", "merge"):
                self.data[step]["entry_scope"] = bad
            self.assertTrue(pending(self.data))

    def test_unknown_stale_and_missing_review(self):
        review = self.data["assessments"]["dev-cr"]
        for change in (dict(impact="Unknown"), dict(impact="Disabled"),
                       dict(scope="other"), dict(candidate="git:b")):
            with self.subTest(change=change):
                self.data["assessments"]["dev-cr"] = dict(review, **change)
                self.assertTrue(pending(self.data))
        del self.data["assessments"]["dev-cr"]
        self.assertTrue(pending(self.data))

    def test_disabled_requires_policy(self):
        for value in (" ", "Unknown", "TBD", "project-policy@v2", {}):
            self.assertEqual(pending({"disabled_by": value}), ["policy"])
        policy = dict(project="shop", scope="orders", source="AGENTS.md", version="v2")
        data = dict(project="shop", scope="orders", disabled_by=policy)
        self.assertEqual(pending(data), [])
        for key, value in (("project", "other"), ("scope", "returns"), ("version", " tBd "),
                           ("source", "UNKNOWN"), ("version", None), ("source", "待确认")):
            self.assertEqual(pending(dict(data, disabled_by=dict(policy, **{key: value}))), ["policy"])
        self.assertTrue(pending(dict(data, assessments={})))

    def test_single_skill_requirement_handoff(self):
        text = (ROOT / "dev-req/SKILL.md").read_text(encoding="utf-8")
        for term in ("允许跨技能调用", "单技能", "不嵌套", "单独分派", "核对实际提案", "未完成"):
            self.assertIn(term, text)

    def test_skill_entry_points(self):
        for name in ("dev-req", "dev-impl", "dev-cr", "dev-val", "dev-orch"):
            path = ROOT / name / ("AGENT.md" if name == "dev-orch" else "SKILL.md")
            text = path.read_text(encoding="utf-8")
            self.assertIn("references/rule-impact.md", text, name)
            self.assertNotIn("--run-context", text, name)


if __name__ == "__main__":
    unittest.main()
