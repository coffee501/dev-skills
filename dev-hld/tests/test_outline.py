import re
import unittest
from pathlib import Path


class ArchitectureOutlineTests(unittest.TestCase):
    def test_reader_order_and_coverage(self):
        doc = (Path(__file__).resolve().parents[1] / "references/outline.md").read_text("utf8")
        titles = "设计概述 总体架构 模块设计 关键设计决策 核心业务流程 数据与集成设计 非功能设计 兼容、迁移与架构演进 设计验证与风险".split()
        self.assertEqual(re.findall(r"^## [0-9]+[.] (.+)$", doc, re.M), titles)
        for number, title in enumerate(titles, 1):
            self.assertIn(f"{number}. [{title}](#{number}-{title.replace('、', '')})", doc)
        chapters = re.split(r"^## [0-9]+[.] .+$", doc, flags=re.M)
        for number, phrase in [(3, "需求与模块"), (5, "保障机制"), (6, "数据权威方"),
                               (7, "信任边界"), (9, "反查"), (9, "不重复")]:
            self.assertIn(phrase, chapters[number])


if __name__ == "__main__":
    unittest.main()
