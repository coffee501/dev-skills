"""Check protocol references and replay coverage. Decisions are assessed in replay."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return path.read_text(encoding="utf-8")


class FixContract(unittest.TestCase):
    def test_reachable_guides(self):
        links = re.findall(r"\]\(([^)]+\.md)\)", read(ROOT / "SKILL.md"))
        expected = set((ROOT / "references").glob("*.md"))
        expected.add(ROOT / "templates/fix-report.md")
        linked = {(ROOT / link).resolve() for link in links}
        self.assertLessEqual(expected, linked)
        for path in linked:
            self.assertTrue(path.is_file(), path)
            self.assertFalse(path.is_relative_to(ROOT / "tests"), path)

    def test_replay_catalog(self):
        cases = json.loads(read(ROOT / "tests/behavior-cases.json"))
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        self.assertLessEqual({f"FIX-{i:02}" for i in range(1, 26)}, {c["id"] for c in cases})
        for case in cases:
            with self.subTest(case=case["id"]):
                for key in ("scenario", "expected", "check"):
                    self.assertTrue(case[key].strip())
                guide = ROOT / case["guide"]
                self.assertTrue(guide.is_file())
                if case["expected"].startswith("dev-") or case["expected"] == "G0":
                    self.assertIn(case["expected"], read(guide))

    def test_candidate_evidence_and_closure_authority(self):
        report = read(ROOT / "references/report-contract.md")
        verification = read(ROOT / "references/regression-verification.md")
        for identifier in ("IMP", "BUILD", "REV", "RUN", "EVD", "DEFECT", "GATE"):
            self.assertRegex(report, rf"(?<![A-Z]){identifier}(?![A-Z])")
        for identifier in ("dev-val", "DEFECT", "GATE"):
            self.assertIn(identifier, verification)


if __name__ == "__main__":
    unittest.main()
