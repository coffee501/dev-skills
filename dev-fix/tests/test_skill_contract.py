"""Check reachable guidance, decision tables and usable report structure."""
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
        self.assertEqual({ROOT / link for link in links}, expected)

    def test_decisions(self):
        cases = json.loads(read(ROOT / "tests/behavior-cases.json"))
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        self.assertTrue({f"FIX-{i:02}" for i in range(1, 21)} <= {c["id"] for c in cases})
        for case in cases:
            with self.subTest(case=case["id"]):
                key, expected = case["scenario"], case["expected"]
                lines = read(ROOT / case["guide"]).splitlines()
                if case["guide"].endswith(("classification.md", "verification.md")):
                    rows = [line.split("|")[1:3] for line in lines if line.startswith("| ")]
                    matches = [result for condition, result in rows if key in condition]
                    self.assertEqual(len(matches), 1)
                    self.assertIn(expected, matches[0])
                else:
                    self.assertTrue(any(case["anchor"] in line and expected in line for line in lines))

    def test_report_tables(self):
        sections = re.split(r"^## \d+\. ", read(ROOT / "templates/fix-report.md"), flags=re.M)
        self.assertEqual(len(sections), 12)
        for section in sections[1:]:
            for block in section.split("\n\n"):
                if block.startswith("|"):
                    rows = block.strip().splitlines()
                    self.assertGreaterEqual(len(rows), 3)
                    self.assertEqual(len({row.count("|") for row in rows}), 1)


if __name__ == "__main__":
    unittest.main()
