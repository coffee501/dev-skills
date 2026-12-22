import unittest
from pathlib import Path


class ReaderOutlineTests(unittest.TestCase):
    def test_reader_contract(self):
        outline = (Path(__file__).resolve().parents[1] / "references/outline.md").read_text("utf8")
        for term in ['评审范围与覆盖情况', '问题汇总', '违反的业务规则', '回归验证', '复审', '默认隐藏']:
            self.assertIn(term, outline)
        self.assertNotIn('可引用协议编号', outline)


if __name__ == "__main__":
    unittest.main()
