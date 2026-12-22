"""Contract regressions for reader decisions and handoffs."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "dev-orch/references/pending-items.md"


class PendingDisplayTests(unittest.TestCase):
    def test_formal_outlines(self):
        for skill in ("req", "hld", "lld"):
            with self.subTest(skill=skill):
                outline = ROOT / f"dev-{skill}/references/outline.md"
                text = outline.read_text("utf8")
                self.assertIn("[待确认事项](../../dev-orch/references/pending-items.md)", text)
                self.assertLess(text.index("document-info.md"), text.index("pending-items.md"))

    def test_single_public_template(self):
        guide = GUIDE.read_text("utf8")
        self.assertEqual(guide.count("## 待确认事项"), 1)
        self.assertIn("当前共 N 项待确认，其中 M 项阻塞后续工作。", guide)
        self.assertIn("当前无待确认事项。", guide)
        header = [line for line in guide.splitlines() if line.startswith("| 序号")]
        self.assertEqual(header, ["| 序号 | 待确认问题 | 建议方案 | 影响范围 | 确认人 | 是否阻塞 |"])
        for term in ("不生成空表", "局部", "稳定", "去重", "不重复询问", "重新打开", "确认依据"):
            self.assertIn(term, guide)

    def test_consumer_routes(self):
        for skill in ("impl", "test", "val"):
            with self.subTest(skill=skill):
                self.assertIn("pending-items.md", (ROOT / f"dev-{skill}/SKILL.md").read_text("utf8"))
        handoff = (GUIDE.parent / "handoff-contract.md").read_text("utf8")
        self.assertIn("pending-items.md", handoff)
        for field in ("unresolved", "decisions", "invalidated"):
            self.assertIn(field, GUIDE.read_text("utf8"))


if __name__ == "__main__":
    unittest.main()
