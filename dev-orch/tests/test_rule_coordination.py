from copy import deepcopy
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dev-orch/scripts"))
from check_rule_coordination import pending, follow_ups


class RuleCoordinationTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(candidate="git:a", scope="tasks", assessments={
            role: dict(candidate="git:a", scope="tasks", impact="Unchanged", basis=basis)
            for role, basis in [("dev-req", "REQ-1"), ("dev-impl", "diff:a"), ("dev-cr", "REV-1")]
        })
        self.data["reconciliation"] = dict(
            candidate="git:a", scope="tasks", basis="CTX-1@v1",
            rules=["RULE-1@v1"], behaviors=["review:standard"],
            checks=[dict(rule="RULE-1@v1", behavior="review:standard",
                         existing_rule_assessment="Aligned", basis="TC-1@v1")],
        )

    def test_restoring_a_rule_preserves_original_drift_without_a_new_proposal(self):
        row = self.data["reconciliation"]["checks"][0]
        row.update(existing_rule_assessment="Drifted", affects_current=True)
        self.assertIn("reconciliation", pending(self.data))
        row["resolution"] = dict(candidate="git:a", scope="tasks", basis="EVD-1@v2")
        self.assertEqual(pending(self.data), [])
        for field, value in (("candidate", "old"), ("scope", "other"), ("basis", " ")):
            original = row["resolution"][field]
            row["resolution"][field] = value
            self.assertIn("reconciliation", pending(self.data))
            row["resolution"][field] = original
        row["existing_rule_assessment"] = "Unknown"
        self.assertIn("reconciliation", pending(self.data))

    def test_unchanged_does_not_hide_historical_omissions(self):
        check = self.data["reconciliation"]
        check["behaviors"].append("review:exempt")
        self.assertIn("reconciliation", pending(self.data))
        finding = dict(behavior="review:exempt", existing_rule_assessment="Missing",
                       basis="config:exempt", affects_current=False)
        check["checks"].append(finding)
        self.assertTrue(pending(self.data))
        finding.update(owner="dev-req", follow_up="HOF-1")
        self.assertEqual(pending(self.data), [])
        finding["affects_current"] = True
        self.assertIn("reconciliation", pending(self.data))

    def test_recorded_observation_is_not_a_permanent_confirmation_task(self):
        record = self.data["reconciliation"]
        row = dict(behavior="review:batch", existing_rule_assessment="Missing",
                   affects_current=False, basis="git:a batch.py submit, independent of standard",
                   resolution=dict(candidate="git:a", scope="tasks", fact_kind="observation",
                                   basis=".rules/processes/review.md#batch"))
        record["behaviors"].append(row["behavior"])
        record["checks"].append(row)
        self.assertEqual(pending(self.data), [])
        self.assertEqual(follow_ups(record), [])
        for patch in (dict(affects_current=True), dict(affects_current=None),
                      dict(existing_rule_assessment="Unknown"), dict(rule="RULE-1@v1"),
                      dict(basis=""), dict(follow_up="open decision", owner="dev-req")):
            with self.subTest(patch=patch):
                record["checks"][-1] = dict(row, **patch)
                if "follow_up" not in patch:
                    self.assertIn("reconciliation", pending(self.data))
                self.assertEqual(follow_ups(record), [record["checks"][-1]])
        for key, value in (("candidate", "old"), ("scope", "other"),
                           ("basis", "TBD"), ("fact_kind", "specification")):
            record["checks"][-1] = dict(row, resolution=dict(row["resolution"], **{key: value}))
            self.assertIn("reconciliation", pending(self.data))
            self.assertTrue(follow_ups(record))

    def test_observation_cannot_resolve_a_confirmed_rule_violation(self):
        record = self.data["reconciliation"]
        row = record["checks"][0]
        row.update(existing_rule_assessment="Drifted", affects_current=True,
                   resolution=dict(candidate="git:a", scope="tasks",
                                   fact_kind="observation", basis="batch.md"))
        self.assertIn("reconciliation", pending(self.data))
        self.assertEqual(follow_ups(record), [row])

    def test_cli_reuses_observation_but_keeps_independent_gap(self):
        record = self.data["reconciliation"]
        observed = dict(behavior="review:batch", existing_rule_assessment="Missing",
                        affects_current=False, basis="git:a batch.py submit",
                        resolution=dict(candidate="git:a", scope="tasks", fact_kind="observation",
                                        basis=".rules/processes/review.md#batch"))
        unknown = dict(behavior="review:external", existing_rule_assessment="Unknown",
                       basis="external submit response unavailable", affects_current=False,
                       owner="integration", follow_up="request external contract")
        record["behaviors"].extend([observed["behavior"], unknown["behavior"]])
        record["checks"].extend([observed, unknown])
        script = ROOT / "dev-orch/scripts/check_rule_coordination.py"
        for candidate in ("git:a", "git:a", "git:b"):
            self.data["candidate"] = record["candidate"] = candidate
            for assessment in self.data["assessments"].values():
                assessment["candidate"] = candidate
            result = subprocess.run([sys.executable, str(script)], input=json.dumps(self.data),
                                    text=True, capture_output=True)
            current = candidate == "git:a"
            self.assertEqual(result.returncode, 0 if current else 1, result.stderr)
            self.assertEqual(json.loads(result.stdout), {
                "pending": [] if current else ["reconciliation"],
                "follow_ups": [unknown] if current else [observed, unknown],
            })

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
        checks.append(dict(behavior="review:standard", existing_rule_assessment="Missing",
                           basis="config:exempt", affects_current=False,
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
        common = dict(candidate="git:a", scope="tasks",
                      base=dict(repository="tasks", commit="a"*40, rule_library_version="v1"),
                      entry_scope=[dict(rule_id="RULE-1", version=1, operation="modify"),
                                   dict(rule_id="RULE-2", version=2, operation="add")])
        ref = "RULEINC-1@v1"
        self.data["proposal"] = dict(deepcopy(common), basis="proposal@v1")
        for step in ("binding", "merge"):
            self.data[step] = dict(deepcopy(common), basis=ref, rule_increment_ref=ref)
        self.data["propagation"] = dict(candidate="git:a", scope="tasks", basis="HOF-1@v1",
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
        policy = dict(project="sandbox", scope="tasks", source="AGENTS.md", version="v2")
        data = dict(project="sandbox", scope="tasks", disabled_by=policy)
        self.assertEqual(pending(data), [])
        for key, value in (("project", "other"), ("scope", "reports"), ("version", " tBd "),
                           ("source", "UNKNOWN"), ("version", None), ("source", "待确认")):
            self.assertEqual(pending(dict(data, disabled_by=dict(policy, **{key: value}))), ["policy"])
        self.assertTrue(pending(dict(data, assessments={})))

    def test_single_skill_requirement_handoff(self):
        text = (ROOT / "dev-req/SKILL.md").read_text(encoding="utf-8")
        for target in ("dev-spec", "dev-orch", "RULEINC"):
            self.assertIn(target, text)
        self.data["assessments"]["dev-req"]["impact"] = "Changed"
        self.assertEqual(set(pending(self.data)), {"dev-req", "dev-impl", "dev-cr"})
        self.changed()
        del self.data["proposal"]
        self.assertEqual(pending(self.data), ["proposal"])

    def test_skill_entry_points(self):
        for name in ("dev-req", "dev-impl", "dev-cr", "dev-val", "dev-orch"):
            path = ROOT / name / ("AGENT.md" if name == "dev-orch" else "SKILL.md")
            text = path.read_text(encoding="utf-8")
            self.assertIn("references/rule-impact.md", text, name)
            self.assertNotIn("--run-context", text, name)


if __name__ == "__main__":
    unittest.main()
