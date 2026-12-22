"""Check direct-call safeguards even when no optional reference is loaded."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class DecisionBoundaries(unittest.TestCase):
    def test_approval_and_scope(self):
        for skill in ("req", "hld", "lld"):
            with self.subTest(skill=skill):
                text = (ROOT / f"dev-{skill}/SKILL.md").read_text("utf8")
                for guard in ("逐笔审批", "人工裁决", "证据缺口", "继承"):
                    self.assertIn(guard, text)

    def test_pending_threshold(self):
        text = (ROOT / "dev-orch/references/pending-items.md").read_text("utf8")
        for guard in ("逐笔审批", "资料缺失", "工程细节", "不拆分", "当前范围"):
            self.assertIn(guard, text)

    def test_evidence_boundaries(self):
        for skill in ("spec", "val"):
            with self.subTest(skill=skill):
                text = (ROOT / f"dev-{skill}/SKILL.md").read_text("utf8")
                for guard in ("用户陈述", "实际读取", "实际执行", "推断", "未见", "错配"):
                    self.assertIn(guard, text)


if __name__ == "__main__":
    unittest.main()
