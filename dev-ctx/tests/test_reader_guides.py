import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ReaderGuides(unittest.TestCase):
    def test_optional_business_navigation(self):
        doc = (ROOT / "dev-biz/references/outline.md").read_text("utf8")
        self.assertIn("功能与规则导航（可选）", doc)
        self.assertIn("关键规则", doc)

    def test_context_navigation(self):
        doc = (ROOT / "dev-ctx/references/outline.md").read_text("utf8")
        self.assertIn("| 功能 | 入口位置 | 核心处理 | 数据位置 | 外部依赖 |", doc)
        for term in ("定向理解", "增量刷新", "运行证据", "不得推断", "交接"):
            self.assertIn(term, doc)

    def test_change_report(self):
        spec = ROOT / "dev-spec"
        self.assertIn("references/change-report.md", (spec / "SKILL.md").read_text("utf8"))
        doc = (spec / "references/change-report.md").read_text("utf8")
        for term in ("原规则", "新规则", "验收场景", "仅预览", "已合入", "归档", "已废止"):
            self.assertIn(term, doc)


if __name__ == "__main__":
    unittest.main()
