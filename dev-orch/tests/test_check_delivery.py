import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_delivery import check
from render_pending import render

HEADER = (Path(__file__).parent / "fixtures/document-info.md").read_text("utf8").split("## 展示筛选")[0]
QUESTION = dict(key="loan", question="是否续借？", proposal="待评估", impact="查询|借书",
                owner="馆长", blocking=True, stages=["REQ", "HLD", "LLD"])


class DeliveryTests(unittest.TestCase):
    def test_compact_routes(self):
        root = Path(__file__).resolve().parents[2]
        shared = root / "dev-orch/references"
        for skill in ("dev-req", "dev-hld", "dev-lld"):
            with self.subTest(skill=skill):
                base = root / skill
                entry = (base / "SKILL.md").read_text("utf8")
                for guide in ("document-info.md", "pending-items.md"):
                    path = shared / guide
                    self.assertIn(f"](../dev-orch/references/{guide})", entry)
                    self.assertTrue(path.is_file())
                for duplicate in ("## 文档信息", "## 待确认事项", "十行表", "只压缩正文"):
                    self.assertNotIn(duplicate, entry)
        guide = (shared / "document-info.md").read_text("utf8")
        for term in ("精简", "## 文档信息", "## 待确认事项", "内部编号", "局部结果"):
            self.assertIn(term, guide)
        self.assertIn("](pending-items.md)", guide)

    def test_public_documents(self):
        for stage in QUESTION["stages"]:
            for items in ([], [QUESTION]):
                self.assertEqual(check(HEADER + render(stage, items) + "\n\n## 正文\nLOG-23"), [])

    def test_summary_spacing_and_alignment(self):
        compact = render("REQ", [QUESTION]).replace(" 1 项", "1项")
        self.assertEqual(check(HEADER + compact + "\n\n## 内容\n正文"), [])
        self.assertTrue(check(HEADER + compact.replace("其中1项", "其中2项") + "\n\n## 内容\n正文"))
        self.assertTrue(check(HEADER + compact.replace("| 是 |", "| 是，仅阻塞续借 |") + "\n\n## 内容\n正文"))

    def test_reject_format_drift(self):
        section = render("REQ", [QUESTION])
        for wrong in (HEADER, section + HEADER, HEADER + section * 2,
                      HEADER.replace("责任人", "状态") + section,
                      HEADER + section.replace("当前共 1", "当前共 2"),
                      HEADER + section.replace("| 1 |", "| 2 |"),
                      HEADER + section.replace("是否阻塞", "阻塞"),
                      HEADER + section.replace("| 是 |", "| 否 |"),
                      HEADER + render("LLD", []) + "\n| 空表 |"):
            with self.subTest(wrong=wrong):
                self.assertTrue(check(wrong + "\n\n## 内容\n正文"))

    def test_markdown_structure(self):
        front = HEADER + render("REQ", [QUESTION])
        doc = front + "\n\n## 正文\n说明"
        for bad in (front, front + "\n## 空章节", doc.replace("| 1 |", "\n| 1 |"),
                    "\n".join("    " + line for line in doc.splitlines())):
            self.assertTrue(check(bad))
        self.assertTrue(check(front + "\n## 正文\n```md\n\n```"))
        self.assertEqual(check(front + "\n## 正文\n#123 工单说明"), [])
        sample = doc + "\n\n```md\n## 文档信息\n```"
        self.assertEqual(check(sample), [])
        self.assertTrue(check(sample.replace("## 文档信息\n```", "WIT-001\n```")))

    def test_full_text_scan(self):
        doc = HEADER + render("REQ", []) + "\n\n## 正文\n"
        for leak in ("<!-- CHG-PENDING-001 -->", "[依据](WIT-001)", "见DET-1", "DEV-SUITE-8.1"):
            self.assertTrue(check(doc + leak))


if __name__ == "__main__":
    unittest.main()
