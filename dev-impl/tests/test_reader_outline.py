import unittest
from pathlib import Path


class ReaderOutlineTests(unittest.TestCase):
    def test_reader_contract(self):
        outline = (Path(__file__).resolve().parents[1] / "references/outline.md").read_text("utf8")
        for term in ['功能实现清单', '详细设计', '业务规则', '本地检查结果', '未验证范围', '首次失败', '无独立状态']:
            self.assertIn(term, outline)
        self.assertNotIn('## 4. 本地检查与证据', outline)


if __name__ == "__main__":
    unittest.main()
