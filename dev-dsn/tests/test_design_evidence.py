"""Regression examples use independent, scoped expectations from the design input."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_design import check


class DesignEvidence(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.arch = """# 系统边界
## FLOW-002 部分派车
订单域持有写入权。派车与拆单同一事务，冲突整体回滚。
## 模块任务
| 订单 | FLOW-002 | VAL-002 | 拆单守恒 |
| 派车 | FLOW-002 | VAL-002 | 触发拆单 |
"""
        self.detail = """# 订单
| DET-103 | 拆单 |
## DET-103 拆单
继承 FLOW-002、VAL-002，关联 AC-004、DVAL-101。
### 算法
```text
校验分配
新建子单并迁移关联
若子单量合计不等于原量则回滚
写事件并提交
```
## DET-104 派车
调用 DET-103，冲突方不留新单。
"""
        self.rules = [
            {"file": "概要.md", "section": "FLOW-002 部分派车",
             "requires": ["订单域持有写入权", "冲突整体回滚"]},
            {"file": "概要.md", "section": "模块任务",
             "requires": ["订单 | FLOW-002 | VAL-002 | 拆单守恒", "派车 | FLOW-002 | VAL-002 | 触发拆单"]},
            {"file": "订单.md", "section": "DET-103 拆单",
             "requires": ["FLOW-002、VAL-002", "AC-004、DVAL-101"],
             "ordered": ["校验分配", "新建子单并迁移关联", "若子单量合计不等于原量则回滚", "写事件并提交"]},
            {"file": "订单.md", "section": "DET-104 派车",
             "requires": ["调用 DET-103", "冲突方不留新单"]},
        ]

    def errors(self, rules=None):
        (self.base / "概要.md").write_text(self.arch, encoding="utf-8")
        (self.base / "订单.md").write_text(self.detail, encoding="utf-8")
        return check(self.base, self.rules if rules is None else rules)

    def test_multiple_books_standalone_and_combined(self):
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.errors(self.rules[:2]), [])
        self.assertEqual(self.errors(self.rules[2:]), [])
        self.detail = self.arch + self.detail
        self.assertEqual(self.errors([dict(rule, file="订单.md") for rule in self.rules]), [])

    def test_table_only_wrong_identity_and_moved_algorithm(self):
        original = self.detail
        for change in (
            original.split("## DET-103")[0],
            original.replace("## DET-103 拆单", "## DET-103 查询"),
            original.replace("DVAL-101", "DVAL-102"),
            original.replace("### 算法", "## 其他单元"),
            original.replace("不等于", "等于"),
            original.replace("校验分配\n", "").replace("写事件并提交", "写事件并提交\n校验分配"),
            original + "## DET-103 拆单\n过期副本",
        ):
            self.detail = change
            with self.subTest(text=change):
                self.assertTrue(self.errors())

    def test_scope_and_version_cannot_be_borrowed(self):
        self.arch = self.arch.replace("派车 | FLOW-002", "派车 | FLOW-003")
        self.assertTrue(self.errors())
        self.assertEqual(self.errors(self.rules[2:]), [])
        self.assertTrue(self.errors([dict(self.rules[2], file="不存在.md")]))

    def test_no_empty_or_malformed_approval(self):
        for rules in ([], [{}], [dict(self.rules[0], requires=[])],
                      [dict(self.rules[0], requires="订单")], [dict(self.rules[0], typo=["订单"])],
                      [dict(self.rules[0], file="../外部文件.md")]):
            with self.subTest(rules=rules):
                self.assertTrue(self.errors(rules))

    def test_heading_in_example_does_not_count(self):
        self.detail = "```md\n## DET-104 派车\n调用 DET-103，冲突方不留新单。\n```\n"
        self.assertTrue(self.errors(self.rules[-1:]))


if __name__ == "__main__":
    unittest.main()
