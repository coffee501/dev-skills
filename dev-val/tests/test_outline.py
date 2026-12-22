import re
import unittest
from pathlib import Path


class OutlineTests(unittest.TestCase):
    def test_structure_and_boundaries(self):
        text = (Path(__file__).resolve().parents[1] / "references/outline.md").read_text("utf8")
        headings = re.findall(r"^## [0-9]+[.] (.+)$", text, re.M)
        self.assertEqual(headings, "验证结论 验证范围与环境 逐项验证结果 失败与缺陷分析 未验证范围与剩余风险 通过条件与后续行动".split())
        for term in ['验证目标 | 预期结果 | 实际结果 | 验证结论 | 证据位置', '首次失败', '未形成门禁结论', '不重复']:
            self.assertIn(term, text)


if __name__ == "__main__":
    unittest.main()
