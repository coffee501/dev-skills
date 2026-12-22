import re
import unittest
from pathlib import Path


class OutlineTests(unittest.TestCase):
    def test_structure_and_boundaries(self):
        text = (Path(__file__).resolve().parents[1] / "references/outline.md").read_text("utf8")
        headings = re.findall(r"^## [0-9]+[.] (.+)$", text, re.M)
        self.assertEqual(headings, "测试概述 测试范围与覆盖清单 公共测试环境与数据 功能测试设计 接口与集成测试 专项测试 兼容与回归测试 自动化与执行建议 覆盖缺口与执行条件".split())
        for term in ['业务规则 | 测试场景', '清理与恢复', '尚未验证', '仅引用']:
            self.assertIn(term, text)


if __name__ == "__main__":
    unittest.main()
