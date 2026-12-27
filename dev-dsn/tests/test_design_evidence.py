"""Regression examples use independent, scoped expectations from the design input."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_design import check, sections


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

    def test_section_lookup_keeps_title_keys_for_existing_reports(self):
        headings = sections("# 查询\n## 结果\n空列表\n# 写入\n## 结果\n已提交\n")
        self.assertEqual(list(headings), ["查询", "结果", "写入"])
        self.assertEqual([part.strip() for part in headings["结果"]], ["空列表", "已提交"])

    def test_architecture_maps_reads_and_writes_to_their_own_programs(self):
        self.arch = """# 文档库
## 功能开发清单
| 需求 | 功能 | 程序对象 |
| --- | --- | --- |
| REQ-001 | 检索 | SearchIndex |
| REQ-002 | 归档 | ArchiveHandler |
## 检索
SearchIndex 按阅读范围过滤，再按文档去重分页，无匹配返回空列表。
## 归档
ArchiveHandler 验证归属，存入归档版本，同时写入索引事件，失败保留原版本。
"""
        rules = [
            {"file": "概要.md", "section": "功能开发清单",
             "rows": [["REQ-001", "检索", "SearchIndex"], ["REQ-002", "归档", "ArchiveHandler"]]},
            {"file": "概要.md", "section": "检索",
             "ordered": ["SearchIndex", "按阅读范围过滤", "去重分页", "空列表"]},
            {"file": "概要.md", "section": "归档",
             "ordered": ["ArchiveHandler", "验证归属", "归档版本", "索引事件", "失败保留原版本"]},
        ]
        original = self.arch
        self.assertEqual(self.errors(rules), [])
        for broken in (
            original.replace("检索 | SearchIndex", "检索 | ArchiveHandler"),
            original.split("## 检索")[0],
            original.replace("按阅读范围过滤，再按文档去重分页", "去重分页后按阅读范围过滤"),
            original.replace("失败保留原版本", "失败待定") + "\n## 历史方案\n失败保留原版本",
        ):
            with self.subTest(broken=broken):
                self.arch = broken
                self.assertTrue(self.errors(rules))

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

    def test_repeated_headings_are_scoped_to_the_selected_feature(self):
        self.detail = ("# 设计\n## 导入\n### 异常处理\n撤销写入\n"
                       "## 导出\n### 异常处理\n清理临时文件\n")
        rule = {"file": "订单.md", "section": ["导入", "异常处理"], "requires": ["撤销写入"]}
        self.assertEqual(self.errors([rule]), [])
        for section in ("异常处理", ["导出", "异常处理"], ["设计", "异常处理"],
                        [], ["导入", ""], ["导入", None], [["导入"]]):
            with self.subTest(section=section):
                self.assertTrue(self.errors([dict(rule, section=section)]))
        self.detail += "## 导入\n### 异常处理\n旧方案\n"
        self.assertTrue(self.errors([rule]))

    def test_table_layout_does_not_change_the_expected_contract(self):
        rule = {"file": "订单.md", "section": "字段", "rows": [["版本", "必填"]]}
        self.detail = "## 字段\n名称 | 约束\n--- | ---\n版本 | 必填\n"
        self.assertEqual(self.errors([rule]), [])
        self.detail = self.detail.replace("必填", "可空")
        self.assertTrue(self.errors([rule]))

    def test_architecture_requires_real_edges_in_one_named_diagram(self):
        rule = dict(self.rules[0], diagram="flowchart",
                    requires=["D -->|提交| P", "P -->|拒绝恢复| D"])
        chart = "```mermaid\nflowchart LR\nD -->|提交| P\nP -->|拒绝恢复| D\n```\n"
        original = self.arch.split("## 模块任务")[0]
        for fence in ("```", "~~~"):
            self.arch = original + chart.replace("```", fence)
            self.assertEqual(self.errors([rule]), [])
        for broken in (
            chart.replace("mermaid", "text"),
            chart.replace("flowchart LR", "sequenceDiagram"),
            chart.replace("P -->", "%% P -->"),
            chart.replace("P -->", "```\nP -->"),
            chart.replace("P -->", "```\n```mermaid\nflowchart LR\nP -->"),
            "````markdown\n" + chart + "````\n",
            "## 另一条流程\n" + chart,
            chart.rstrip("`\n"),
        ):
            self.arch = original + broken
            with self.subTest(broken=broken):
                self.assertTrue(self.errors([rule]))
        for malformed in ("", None, [], "flowchart LR"):
            self.assertTrue(self.errors([dict(rule, diagram=malformed)]))

    def test_contract_facts_stay_in_the_same_table_row(self):
        table = ("| 字段 | 类型 | 约束 |\n| :--- | --- | ---: |\n"
                 "| order_id | varchar(36) | NN |\n| qty | decimal(18,6) | 可空 |\n")
        rule = {"file": "订单.md", "section": "字段定义",
                "rows": [["order_id", "varchar(36)", "NN"], ["qty", "decimal(18,6)", "可空"]]}
        self.detail += "## 字段定义\n"
        prefix = self.detail
        self.detail += table
        self.assertEqual(self.errors([rule]), [])
        for broken in (table.replace("NN", "可空").replace("18,6) | 可空", "18,6) | NN"),
                       table.replace("qty", "actual_qty"), table.replace("18,6", "18,3"),
                       "```md\n" + table + "```", "<!--\n" + table + "-->",
                       "## 历史版本\n" + table, table.split("\n", 2)[2], table + "\n" + table):
            self.detail = prefix + broken
            with self.subTest(broken=broken):
                self.assertTrue(self.errors([rule]))

    def test_contract_rows_preserve_escaped_pipes_and_ignore_example_tables(self):
        table = ("| 方法 | 路径 | 权限 |\n| --- | --- | --- |\n"
                 "| POST | /orders/split | OWNER\\|ADMIN |\n")
        rule = {"file": "订单.md", "section": "访问",
                "rows": [["POST", "/orders/split", "OWNER|ADMIN"]]}
        self.detail += "## 访问\n~~~~md\n" + table + "~~~~\n" + table
        self.assertEqual(self.errors([rule]), [])
        self.detail = self.detail.removesuffix(table) + table.replace(r"\|", "|")
        self.assertTrue(self.errors([rule]))

    def test_contract_rules_reject_ambiguous_or_invalid_rows(self):
        base = dict(self.rules[2])
        for bad in ([], None, [[]], "a", [["id"]], [[None, 1]], [["id", " "]], ["id", "NN"]):
            self.assertTrue(self.errors([dict(base, rows=bad)]))
        self.assertTrue(self.errors([dict(base, rows=[["a", "b"]], diagram="flowchart")]))

    def test_sequence_checks_order_inside_diagram_only(self):
        self.arch = self.arch.split("## 模块任务")[0]
        self.arch += "先记录 后通知\n```mermaid\nsequenceDiagram\nA->>B: 先记录\nB->>C: 后通知\n```\n"
        rule = dict(self.rules[0], diagram="sequenceDiagram", requires=[], ordered=["先记录", "后通知"])
        self.assertEqual(self.errors([rule]), [])
        self.arch = self.arch.replace("A->>B: 先记录", "A->>B: 其他动作")
        self.assertTrue(self.errors([rule]))


if __name__ == "__main__":
    unittest.main()
