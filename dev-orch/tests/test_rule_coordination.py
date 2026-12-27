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
        self.data["reconciliation"] = dict(
            candidate="git:a", scope="orders", basis="CTX-1@v1",
            rules=["RULE-1@v1"], behaviors=["refund:standard"],
            checks=[dict(rule="RULE-1@v1", behavior="refund:standard",
                         existing_rule_assessment="Aligned", basis="TC-1@v1")],
        )

    def test_unchanged_does_not_hide_historical_omissions(self):
        check = self.data["reconciliation"]
        check["behaviors"].append("refund:vip")
        self.assertIn("reconciliation", pending(self.data))
        finding = dict(behavior="refund:vip", existing_rule_assessment="Missing",
                       basis="config:vip", affects_current=False)
        check["checks"].append(finding)
        self.assertTrue(pending(self.data))
        finding.update(owner="dev-req", follow_up="HOF-1")
        self.assertEqual(pending(self.data), [])
        finding["affects_current"] = True
        self.assertIn("reconciliation", pending(self.data))

    def test_unmapped_rule_or_stale_comparison_blocks(self):
        check = self.data["reconciliation"]
        for key, value in (("rules", ["RULE-1@v1", "RULE-2@v1"]),
                           ("candidate", "git:old"), ("checks", []), ("scope", "other"),
                           ("behaviors", [None]), ("rules", [])):
            with self.subTest(key=key):
                self.assertTrue(pending(dict(self.data, reconciliation=dict(check, **{key: value}))))
        del self.data["reconciliation"]
        self.assertTrue(pending(self.data))

    def test_one_path_cannot_be_matched_and_missing(self):
        checks = self.data["reconciliation"]["checks"]
        checks.append(dict(behavior="refund:standard", existing_rule_assessment="Missing",
                           basis="config:vip", affects_current=False,
                           owner="dev-req", follow_up="HOF-1"))
        for order in (checks, checks[::-1]):
            self.data["reconciliation"]["checks"] = order
            self.assertIn("reconciliation", pending(self.data))

    def test_conflicts_and_unverified_paths(self):
        check = self.data["reconciliation"]
        for status in ("Drifted", "Unknown", "Obsolete", "Missing", "invalid"):
            check["checks"][0].update(existing_rule_assessment=status, affects_current=True)
            self.assertTrue(pending(self.data))
        check.update(rules=[], behaviors=[], checks=[])
        self.assertTrue(pending(self.data))
        check["not_applicable"] = "build tooling only"
        self.assertEqual(pending(self.data), [])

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

    def test_external_base_requires_the_same_snapshot_at_every_step(self):
        self.changed()
        for step in ("proposal", "binding", "merge"):
            self.data[step]["base"] = dict(rule_library_version="v1", external_snapshot=dict(
                system="registry", locator="rules", digest="sha256:" + "a" * 64))
        self.assertFalse(pending(self.data))
        self.data["binding"]["base"]["external_snapshot"]["locator"] = "other"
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
