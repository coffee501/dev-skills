import sys
import unittest
from subprocess import CalledProcessError, CompletedProcess
from unittest.mock import patch
from pathlib import Path
from datetime import datetime, timedelta, timezone

import test_rule_merge as fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepare_rule_bundle import git_context, prepare, ready_increment


class BundleTests(unittest.TestCase):
    def setUp(self):
        case = fixtures.RuleMergeTests()
        self.inc = case.increment()
        self.inc["status"] = "ReadyForMerge"
        ev, gate, impact = case.evidence(), case.gate(), case.impact()
        ev["validity"]["freshness_until"] = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        ev["observations"] += ["\r", " "]
        ev["sources"] = []
        impact.pop("inputs")
        impact["impact_assessment"] = dict(status="NeedsReassessment", scope=["TC-001"], basis=["rule change"])
        self.draft = dict(
            plan=dict(basis=["PLAN-1@v1"], required=gate["validation_targets"], excluded=["live integration"], unverified=[]),
            runs={ev["run_ref"]: dict(ev["applies_to"], candidate=self.inc["candidate"].copy())},
            gate=gate, evidence=[ev], impact=impact,
        )

    def test_ready_preserves_confirmation_and_checks_scope(self):
        self.inc.update(status="Draft", updated_at="2025-12-01T00:00:00+00:00")
        ready = ready_increment(self.inc)
        self.assertEqual(ready["status"], "ReadyForMerge")
        self.assertEqual(ready["confirmation"], self.inc["confirmation"])
        self.inc["confirmation"]["scope"] = ["model only"]
        with self.assertRaisesRegex(ValueError, "confirmation.scope"):
            ready_increment(self.inc)

    @patch("prepare_rule_bundle.subprocess.run")
    def test_git_warning_is_not_a_diff_or_target(self, run):
        self.inc["applies_to"]["target"] = "different-target"
        for code, error in [(0, None), (1, ValueError), (128, CalledProcessError)]:
            run.side_effect = [CompletedProcess([], 0, "candidate-v1\n", "warning"),
                               CompletedProcess([], 0), CompletedProcess([], code, "", "warning")]
            if error:
                with self.assertRaises(error):
                    git_context(self.inc, ["handler.py"])
            else:
                self.assertEqual(git_context(self.inc, ["handler.py"])["target"], "different-target")

    def test_unresolved_description_is_not_an_artifact(self):
        impact = self.draft["impact"]
        impact.pop("invalidated")
        impact["impact_assessment"]["status"] = "Unknown"
        impact["unresolved"] = ["external configuration applicability"]
        self.draft["downstream_refs"] = impact["unresolved"]
        with self.assertRaisesRegex(ValueError, "artifact IDs"):
            prepare(self.inc, self.draft)
        self.draft["downstream_refs"] = []
        result = prepare(self.inc, self.draft)["impact.json"]
        self.assertEqual(result["invalidated"], [])
        self.assertEqual(result["unresolved"], impact["unresolved"])

    def test_target_mismatch_is_not_silently_rebound(self):
        self.draft["runs"]["RUN-001@v1"]["target"] = "handler.py"
        with self.assertRaisesRegex(ValueError, "target mismatch"):
            prepare(self.inc, self.draft)

    def test_unrelated_ac_blocks_bundle_but_not_ready(self):
        ready_increment(self.inc)
        self.draft["evidence"][0]["expected_sources"] = ["AC-999@v1"]
        with self.assertRaisesRegex(ValueError, "rule_coverage"):
            prepare(self.inc, self.draft)

    def test_first_output(self):
        docs = prepare(self.inc, self.draft)
        ev = docs["evidence-1.json"]
        self.assertEqual(ev["applies_to"]["candidate_version"], "candidate-v1")
        self.assertEqual(len(ev["observations"]), 1)
        self.assertIn("AC-031@v2", ev["sources"])
        self.assertIn("live integration", docs["gate.json"]["reason"])
        self.assertEqual(docs["impact.json"]["inputs"], ["RULE-017@v2"])

    def test_wrong_candidate(self):
        self.draft["runs"]["RUN-001@v1"]["candidate"]["version"] = "old"
        with self.assertRaisesRegex(ValueError, "candidate mismatch"):
            prepare(self.inc, self.draft)

    def test_required_gap_cannot_be_erased(self):
        self.draft["plan"]["unverified"] = ["GAP-1"]
        with self.assertRaisesRegex(ValueError, "unverified_scope"):
            prepare(self.inc, self.draft)

    def test_missing_assessment(self):
        self.draft["impact"].pop("impact_assessment")
        with self.assertRaisesRegex(ValueError, "impact_assessment"):
            prepare(self.inc, self.draft)


if __name__ == "__main__":
    unittest.main()
