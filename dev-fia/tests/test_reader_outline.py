import unittest
from pathlib import Path


class ReaderOutlineTests(unittest.TestCase):
    def test_reader_contract(self):
        outline = (Path(__file__).resolve().parents[1] / "references/outline.md").read_text("utf8")
        for term in ['## 文档信息', '功能与接口清单', '联调检查项', '公开契约', '联调结论与剩余问题', '内部追踪']:
            self.assertIn(term, outline)
        self.assertNotIn('- `FIA` 编号', outline)


if __name__ == "__main__":
    unittest.main()
