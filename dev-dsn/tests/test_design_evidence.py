"""Regression examples use independent, scoped expectations from the design input."""
import json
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
## FLOW-002 并行处理前的批次拆分
批次模块持有写入权。调度登记与批次拆分在同一事务内完成，冲突整体回滚。
## 模块任务
| 批次 | FLOW-002 | VAL-002 | 分片前后记录总数不变 |
| 调度 | FLOW-002 | VAL-002 | 触发批次拆分 |
"""
        self.detail = """# 批次
| DET-103 | 拆分批次 |
## DET-103 拆分批次
继承 FLOW-002、VAL-002，关联 AC-004、DVAL-101。
### 算法
```text
校验分配
若任一原记录被遗漏或重复分配则拒绝
创建分片并迁移记录关联
若各分片记录数之和不等于原批次记录数则回滚
写事件并提交
```
## DET-104 登记调度
调用 DET-103，冲突方不保留新分片。
"""
        self.rules = [
            {"file": "概要.md", "section": "FLOW-002 并行处理前的批次拆分",
             "requires": ["批次模块持有写入权", "冲突整体回滚"]},
            {"file": "概要.md", "section": "模块任务",
             "requires": ["批次 | FLOW-002 | VAL-002 | 分片前后记录总数不变",
                          "调度 | FLOW-002 | VAL-002 | 触发批次拆分"]},
            {"file": "详设.md", "section": "DET-103 拆分批次",
             "requires": ["FLOW-002、VAL-002", "AC-004、DVAL-101"],
             "ordered": ["校验分配", "若任一原记录被遗漏或重复分配则拒绝", "创建分片并迁移记录关联",
                         "若各分片记录数之和不等于原批次记录数则回滚", "写事件并提交"]},
            {"file": "详设.md", "section": "DET-104 登记调度",
             "requires": ["调用 DET-103", "冲突方不保留新分片"]},
        ]

    def test_typed_contracts_are_scoped_to_each_end_and_direction(self):
        fields = ["ids:Key[]", "note:Text?"]
        rules = [
            {"file": name, "section": section, "contracts": [
                {"entry": entry, "column": column, "fields": fields}]}
            for name, section, entry, column in [
                ("读取详设.md", "读取", "read", 3), ("详设.md", "导入", "import", 2)]]
        reader = self.base / "读取详设.md"
        contract = "# 读取\n入口 | 入 | 出\n---|---|---\nread | q:Query | ids:Key[]、note:Text?"
        reader.write_text(contract, encoding="utf-8")
        self.detail = ("# 导入\n|方法|入|出|\n|---|---|---|\n"
                       "|importAll|ids:Key[]、note:Text?|ok:Bool|\n"
                       "|`import` (v2)|`note: Text?`、ids : Key[]|ids:Key[]、note:Text?|")
        self.assertEqual([], self.errors(rules))
        for bad in ["id:Key[]", "ids:Key", "ids:Key[]?", "ids:Key2[]", "Ids:Key[]",
                    "ids:Key[]、ids:Key", "<!--ids:Key[]-->"]:
            with self.subTest(bad=bad):
                original = self.detail
                self.detail = original.replace("ids : Key[]", bad)
                self.assertIn("ids:Key[]", " ".join(self.errors(rules)))
                self.detail = original
        self.detail += "\n|import|ids:Key[]、note:Text?|ok:Bool|"
        self.assertTrue(self.errors(rules))
        reader.write_text(contract.replace("note:Text?", "note:Text"), encoding="utf-8")
        self.assertIn("note:Text?", " ".join(self.errors(rules[:1])))

    def test_invalid_contract_checklists_fail_closed(self):
        spec = {"entry": "save", "column": 2, "fields": ["key:Id"]}
        for invalid in [None, [], [None], [{}], [dict(spec, unknown=1)], [dict(spec, entry=" ")],
                        *[[dict(spec, column=c)] for c in (True, 1, "3")],
                        *[[dict(spec, fields=f)] for f in ([], ["a"], ["a:B", "a:B?"], [2])]]:
            with self.subTest(invalid=invalid):
                rule = dict(self.rules[0], contracts=invalid)
                self.assertIn("contracts", " ".join(self.errors([rule])))
        self.assertIn("contracts", " ".join(self.errors([
            dict(self.rules[0], diagram="flowchart", contracts=[spec])])))

    def test_contract_suffixes_cannot_turn_arrays_or_optional_fields_into_scalars(self):
        doc = "# 解析\n方法 | 输出\n---|---\nparse | "
        spec = {"entry": "parse", "column": 2, "fields": ["line.number:Int"]}
        rule = {"file": "详设.md", "section": "解析", "contracts": [spec]}
        for value in ["Int []", "Int ?", "Int [ ] ?", "Int<Long>", "Int.Other"]:
            with self.subTest(value=value):
                self.detail = doc + "line.number:" + value
                self.assertTrue(self.errors([rule]))
        spec["fields"] = ["line.number:Int[]?"]
        self.detail = doc + "**line.number**： Int [ ] ?"
        self.assertEqual([], self.errors([rule]))
        self.detail = doc + "other.line.number:Int[]?"
        self.assertTrue(self.errors([rule]))

    def test_recovery_uses_evidence_available_at_each_interruption(self):
        rules = [{"file": "详设.md", "section": "导入", "relations": [
            {"when": ["受理"], "expect": ["保存行号"]},
            {"when": ["恢复"], "expect": ["读取行号"], "reject": ["重新编号"]},
            {"when": ["结果未知"], "expect": ["先查证", "核实提交结果"]},
            {"when": ["已成功"], "expect": ["复用结果", "跳过写入"], "reject": ["再次写入"]}]}]
        valid = ("# 导入\n1. 受理时保存行号。\n2. 恢复时读取行号。\n"
                 "3. 结果未知先查证。\n4. 已成功则复用结果。")
        for text in (valid, valid.replace("先查证", "核实提交结果").replace("复用结果", "跳过写入")):
            self.detail = text
            self.assertEqual([], self.errors(rules))
        for before, after in [
            ("受理时保存行号", "受理时登记批次\n- 首次执行才保存行号"),
            ("读取行号", "读取行号并重新编号"),
            ("结果未知先查证", "结果未知直接重试"),
            ("已成功则复用结果", "已成功则复用结果并再次写入"),
        ]:
            with self.subTest(after=after):
                self.detail = valid.replace(before, after)
                self.assertTrue(self.errors(rules))

    def errors(self, rules=None):
        (self.base / "概要.md").write_text(self.arch, encoding="utf-8")
        (self.base / "详设.md").write_text(self.detail, encoding="utf-8")
        return check(self.base, self.rules if rules is None else rules)

    def test_multiple_books_standalone_and_combined(self):
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.errors(self.rules[:2]), [])
        self.assertEqual(self.errors(self.rules[2:]), [])
        self.detail = self.arch + self.detail
        self.assertEqual(self.errors([dict(rule, file="详设.md") for rule in self.rules]), [])

    def test_delivery_example_accepts_a_single_feature_without_history(self):
        guide = (ROOT / "references/delivery.md").read_text(encoding="utf-8")
        rules = json.loads(guide.split("```json\n", 1)[1].split("```", 1)[0])
        draft = self.base / "草稿.md"
        current = "# DET-03 保存草稿\n## 处理\n版本过期时不写入。"
        draft.write_text(current, encoding="utf-8")
        self.assertEqual(check(self.base, rules), [])
        draft.write_text(current.replace("不写入", "不拒绝，仍提交") + "\n# 历史\n" +
                         "## 处理\n版本过期时拒绝。", encoding="utf-8")
        self.assertTrue(check(self.base, rules))

    def test_single_subject_relations_do_not_require_headings_or_tables(self):
        rule = {"file": "详设.md", "scope": "document", "relations": [
            {"when": ["显式 0", "值为零"], "expect": ["关闭", "停用"],
             "reject": ["继承上层值", "不关闭"]}]}
        for text in ("显式 0 表示关闭。", "# 配置生效规则\n值为零时停用。",
                     "## 读取配置\n- **显式 0** 表示关闭。",
                     "输入 | 结果\n--- | ---\n显式 0 | 关闭"):
            with self.subTest(text=text):
                self.detail = text
                self.assertEqual(self.errors([rule]), [])
        for text in ("不能认为显式 0 表示关闭，应当继承上层值。", "值为零时不关闭。",
                     "显式 0 时跳过。\n\n缺省时关闭。", "## 显式 0 表示关闭"):
            with self.subTest(text=text):
                self.detail = text
                self.assertTrue(self.errors([rule]))

    def test_heading_id_survives_rewording_without_borrowing_from_other_units(self):
        rule = {"file": "详设.md", "section_id": "DET-103", "relations": [
            {"when": ["版本过期"], "expect": ["拒绝"], "reject": ["仍提交"]}]}
        for title in ("## DET-103 保存", "### 2. 更新草稿（`DET-103`）", "# **DET-103**"):
            self.detail = f"{title}\n版本过期时拒绝。"
            self.assertEqual(self.errors([rule]), [])
        for wrong in ("DET-1030", "DET-103-a", "DET-103.1", "XDET-103", "DET-103@v2"):
            self.detail = f"## {wrong}\n版本过期时拒绝。"
            self.assertTrue(self.errors([rule]))
        good = "## DET-103\n版本过期时拒绝。\n"
        for bad in (good + good, "<!--\n" + good + "-->", "```md\n" + good + "```",
                    "## DET-103\n版本过期时仍提交。\n## 历史\n版本过期时拒绝。"):
            self.detail = bad
            self.assertTrue(self.errors([rule]))

    def test_scope_is_explicit_and_never_widens_on_lookup_failure(self):
        base = {"file": "详设.md", "relations": [{"when": ["冲突"], "expect": ["拒绝"]}]}
        self.detail = "## DET-1 保存\n冲突时拒绝。"
        for spec in ({}, {"section": "保存"}, {"scope": "unknown"}, {"section_id": ""},
                     {"section_id": ["DET-1"]}, {"section_id": "DET-1", "section": "DET-1 保存"},
                     {"section_id": "DET-1", "scope": "document"},
                     {"scope": "document", "section": "DET-1 保存"}):
            with self.subTest(spec=spec):
                self.assertTrue(self.errors([dict(base, **spec)]))

    def test_relations_allow_equivalent_steps_and_tables_without_old_signatures(self):
        rules = [{"file": "详设.md", "section": "合并草稿",
                  "relations": [{"when": ["版本过期", "版本冲突"], "expect": ["拒绝", "不写入"],
                                 "reject": ["仍提交"]}]}]
        for text in ["1. 版本过期就拒绝本次保存。", "遇到**版本冲突**时，\n不写入任何草稿。",
                     "| 条件 | 结果 |\n| --- | --- |\n| 版本冲突 | 拒绝 |",
                     "```text\n若版本过期 → 拒绝\n```"]:
            with self.subTest(text=text):
                self.detail = "# 合并草稿\n" + text
                self.assertEqual(self.errors(rules), [])

    def test_relations_cannot_borrow_the_result_from_a_different_branch(self):
        rules = [{"file": "详设.md", "section": "合并草稿",
                  "relations": [{"when": ["冲突"], "expect": ["拒绝"], "reject": ["仍提交"]}]}]
        for text in ["冲突时返回。\n\n无权限则拒绝。", "1. 冲突时返回\n2. 其他情况拒绝",
                     "| 冲突 | 返回 |\n| 越权 | 拒绝 |", "<!-- 冲突则拒绝 -->",
                     "冲突时拒绝。\n\n遇到冲突仍提交。", "## 冲突时拒绝\n无结果",
                     "```mermaid\nflowchart LR\n冲突 --> 拒绝\n```",
                     "```text\n冲突: 返回\n超额: 拒绝\n```"]:
            with self.subTest(text=text):
                self.detail = "# 合并草稿\n" + text + "\n# 历史记录\n冲突时拒绝"
                self.assertTrue(self.errors(rules))

    def test_relations_respect_quoted_blocks_and_table_boundaries(self):
        rules = [{"file": "详设.md", "section": "保存",
                  "relations": [{"when": ["冲突"], "expect": ["拒绝"], "reject": ["放行"]}]}]
        for text, valid in [
            ("> - 冲突时放弃\n> - 越权时拒绝", False),
            ("> > 1. 冲突时返回\n> > 2. 越权时拒绝", False),
            ("> 冲突\n其他情况拒绝", False),
            ("> ## 冲突时拒绝", False),
            ("> ~~~mermaid\n> 冲突 --> 拒绝\n> ~~~", False),
            ("> - 冲突时\n>   拒绝保存", True),
            ("| 冲突 | 拒绝 |\n| --- | --- |\n| 是 | 否 |", False),
            ("冲突 | 放行\n--- | ---\n冲突 | 拒绝", True),
            ("> 条件 | 结果\n> --- | ---\n> 冲突 | 拒绝", True),
            ("条件 | 结果\n--- | ---\n冲突 | 返回\n越权 | 拒绝", False),
            ("~~~text\n冲突 || 越权 => 拒绝\n~~~", True),
            ("- 冲突 || 越权 => 拒绝", True),
            ("~~~mermaid\n> 冲突 --> 拒绝\n~~~", False),
        ]:
            with self.subTest(text=text):
                self.detail = "# 保存\n" + text
                self.assertEqual(not self.errors(rules), valid)

    def test_only_a_table_header_and_separator_turn_pipes_into_row_boundaries(self):
        rules = [{"file": "详设.md", "section": "保存",
                  "relations": [{"when": ["冲突"], "expect": ["拒绝"], "reject": ["放行"]}]}]
        for text, valid in [
            ("冲突 | 越权 => 拒绝", True),
            ("> - 若 `冲突 | 越权`，\n>   拒绝保存。", True),
            ("冲突时\n返回 `拒绝 | 原因`。", True),
            ("- 冲突 | 越权时返回\n- 超限时拒绝", False),
            ("| 冲突 | 返回 |\n越权时拒绝", False),
            ("冲突时拒绝。\n\n冲突 | 越权 => 放行", False),
            ("冲突时返回\n条件 | 结果\n--- | ---\n越权 | 拒绝", False),
            ("冲突 | 越权 => 拒绝\n条件 | 结果\n--- | ---\n成功 | 放行", True),
        ]:
            with self.subTest(text=text):
                self.detail = "# 保存\n" + text
                self.assertEqual(not self.errors(rules), valid)

    def test_relations_preserve_calculation_and_ignore_emphasis(self):
        rules = [{"file": "详设.md", "section": "数据长度",
                  "relations": [{"when": ["等长分块"], "expect": ["总长度=块数*块长"]}]}]
        self.detail = "# 数据长度\n**等长分块**时\n**总长度** = 块数 * 块长"
        self.assertEqual(self.errors(rules), [])
        self.detail = "# 数据长度\n等长分块时，`总长度=块数块长`"
        self.assertTrue(self.errors(rules))

    def test_invalid_relation_rules_are_not_silently_ignored(self):
        for value in (None, [], ["hold"], [{}], [{"when": [], "expect": ["a"]}],
                      [{"when": "x", "expect": ["a"]}], [{"when": ["x"], "expect": [1]}],
                      [{"when": ["x"], "expect": ["a"], "extra": []}]):
            with self.subTest(value=value):
                self.assertTrue(self.errors([dict(self.rules[2], relations=value)]))

    def test_critical_lines_keep_branch_result_and_order_local_to_the_feature(self):
        steps = ["校验分配", "若各分片记录数之和不等于原批次记录数则回滚", "写事件并提交"]
        rules = [{"file": "详设.md", "section": ["DET-103 拆分批次", "算法"], "lines": steps}]
        self.detail += "\n### 算法\n" + "\n".join(steps)
        self.detail = self.detail.replace(steps[1], "  " + steps[1] + "  ", 1)
        self.assertEqual(self.errors(rules), [])
        original = self.detail
        for change in ("无需校验分配", "校验分配失败仍继续", "<!-- 校验分配 -->",
                       "校验分配\n校验分配", "写事件并提交"):
            with self.subTest(change=change):
                self.detail = original.replace(steps[0], change, 1)
                self.assertTrue(self.errors(rules))
        self.detail = original
        self.assertTrue(self.errors([dict(rules[0], lines=steps[::-1])]))

    def test_line_expectations_reject_ambiguous_input(self):
        for lines in ([], None, "a", [" "], [2], ["a\nb"], ["a", "a"]):
            with self.subTest(lines=lines):
                self.assertTrue(self.errors([dict(self.rules[2], lines=lines)]))

    def test_caller_and_provider_agree_on_current_result_even_if_history_differs(self):
        self.detail += "\n## 历史\n只返回首项\n## 目标\n返回全部结果\n"
        self.arch += "\n## 调用方\n消费全部结果\n"
        rules = [{"file": "详设.md", "section": "目标", "lines": ["返回全部结果"]},
                 {"file": "概要.md", "section": "调用方", "lines": ["消费全部结果"]}]
        self.assertEqual(self.errors(rules), [])
        self.detail = self.detail.replace("只返回首项", "返回全部结果")
        self.assertEqual(self.errors(rules), [])
        self.detail = self.detail.replace("## 目标\n返回全部结果", "## 目标\n只返回首项")
        self.assertEqual(len(self.errors(rules)), 1)
        self.arch = self.arch.replace("消费全部结果", "消费首项")
        self.assertEqual(len(self.errors(rules)), 2)

    def test_current_acceptance_mapping_preserves_prior_fix_and_new_result(self):
        # In this fixture v2 fixed partial writes. v3 only changes error identity.
        rules = [{"file": "导入.md", "section": ["v3", "验收映射"], "rows": [
            ["AC-1", "DET-1", "提交前校验", "新增数=0", "DVAL-1"],
            ["AC-2", "DET-1", "错误响应", "错误项=B", "DVAL-1"],
        ]}]
        table = ("## 验收映射\n验收 | 设计 | 位置 | 一项无效时的结果 | 验证\n"
                 "---|---|---|---|---\n"
                 "AC-1 | DET-1 | 提交前校验 | 新增数=0 | DVAL-1\n"
                 "AC-2 | DET-1 | 错误响应 | 错误项=B | DVAL-1\n")
        source = self.base / "导入.md"
        history = "# v2\n" + table.replace("错误项=B", "错误行=2")
        for current, valid in [
            (table, True),
            (table.replace("新增数=0", "新增数=1"), False),
            (table.replace("错误项=B", "错误行=2"), False),
            (table.replace("提交前校验", ""), False),
            (table.replace("AC-2", "AC-1"), False),
        ]:
            with self.subTest(current=current):
                source.write_text(history + "# v3\n" + current, encoding="utf-8")
                self.assertEqual(not check(self.base, rules), valid)

    def test_section_lookup_keeps_title_keys_for_existing_reports(self):
        headings = sections("# 查询\n## 结果\n空列表\n# 写入\n## 结果\n已提交\n")
        self.assertEqual(list(headings), ["查询", "结果", "写入"])
        self.assertEqual([part.strip() for part in headings["结果"]], ["空列表", "已提交"])

    def test_architecture_covers_capabilities_and_shared_guarantees_without_programs(self):
        original = """# 版本检索
## 功能与模块
| 需求 | 能力 | 责任模块 |
| --- | --- | --- |
| REQ-001 | 检索 | 查询模块 |
| REQ-002 | 发布版本 | 存储模块 |
## 版本可见性
存储模块是版本唯一写入方。版本发布生效后通知查询模块。
索引同步失败时仍可检索旧版本，由查询模块负责恢复。
"""
        rules = [
            {"file": "概要.md", "section": "功能与模块",
             "rows": [["REQ-001", "检索", "查询模块"], ["REQ-002", "发布版本", "存储模块"]]},
            {"file": "概要.md", "section": "版本可见性",
             "requires": ["存储模块是版本唯一写入方", "仍可检索旧版本", "由查询模块负责恢复"],
             "ordered": ["版本发布生效", "通知查询模块"]},
        ]
        self.arch = original
        self.detail = ""
        self.assertEqual(self.errors(rules), [])
        self.detail = original
        for broken in (
            original.replace("检索 | 查询模块", "检索 | 存储模块"),
            original.split("## 版本可见性")[0],
            original.replace("版本发布生效后通知查询模块", "通知查询模块后版本发布生效"),
            original.replace("唯一写入方", "读取方"),
            original.replace("由查询模块负责恢复", "恢复待定") + "\n## 历史方案\n由查询模块负责恢复",
        ):
            with self.subTest(broken=broken):
                self.arch = broken
                self.assertTrue(self.errors(rules))

    def test_detail_cannot_substitute_an_architecture_promise_for_implementation(self):
        self.assertEqual(self.errors(), [])
        self.detail = self.detail.replace("若各分片记录数之和不等于原批次记录数则回滚", "保证分片前后记录总数不变")
        self.assertEqual(self.errors(self.rules[:2]), [])
        self.assertTrue(self.errors(self.rules[2:]))

    def test_table_only_wrong_identity_and_moved_algorithm(self):
        original = self.detail
        for change in (
            original.split("## DET-103")[0],
            original.replace("## DET-103 拆分批次", "## DET-103 查询"),
            original.replace("DVAL-101", "DVAL-102"),
            original.replace("### 算法", "## 其他单元"),
            original.replace("若任一原记录被遗漏或重复分配则拒绝", "仅校验总数"),
            original.replace("不等于", "等于"),
            original.replace("校验分配\n", "").replace("写事件并提交", "写事件并提交\n校验分配"),
            original + "## DET-103 拆分批次\n过期副本",
        ):
            self.detail = change
            with self.subTest(text=change):
                self.assertTrue(self.errors())

    def test_scope_and_version_cannot_be_borrowed(self):
        self.arch = self.arch.replace("调度 | FLOW-002", "调度 | FLOW-003")
        self.assertTrue(self.errors())
        self.assertEqual(self.errors(self.rules[2:]), [])
        self.assertTrue(self.errors([dict(self.rules[2], file="不存在.md")]))

    def test_no_empty_or_malformed_approval(self):
        for rules in ([], [{}], [dict(self.rules[0], requires=[])],
                      [dict(self.rules[0], requires="批次")], [dict(self.rules[0], typo=["批次"])],
                      [dict(self.rules[0], file="../外部文件.md")]):
            with self.subTest(rules=rules):
                self.assertTrue(self.errors(rules))

    def test_heading_in_example_does_not_count(self):
        self.detail = "```md\n## DET-104 登记调度\n调用 DET-103，冲突方不保留新分片。\n```\n"
        self.assertTrue(self.errors(self.rules[-1:]))

    def test_repeated_headings_are_scoped_to_the_selected_feature(self):
        self.detail = ("# 设计\n## 导入\n### 异常处理\n撤销写入\n"
                       "## 导出\n### 异常处理\n清理临时文件\n")
        rule = {"file": "详设.md", "section": ["导入", "异常处理"], "requires": ["撤销写入"]}
        self.assertEqual(self.errors([rule]), [])
        for section in ("异常处理", ["导出", "异常处理"], ["设计", "异常处理"],
                        [], ["导入", ""], ["导入", None], [["导入"]]):
            with self.subTest(section=section):
                self.assertTrue(self.errors([dict(rule, section=section)]))
        self.detail += "## 导入\n### 异常处理\n旧方案\n"
        self.assertTrue(self.errors([rule]))

    def test_table_layout_does_not_change_the_expected_contract(self):
        rule = {"file": "详设.md", "section": "字段", "rows": [["版本", "必填"]]}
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
                 "| batch_id | varchar(36) | NN |\n| weight | decimal(18,6) | 可空 |\n")
        rule = {"file": "详设.md", "section": "字段定义",
                "rows": [["batch_id", "varchar(36)", "NN"], ["weight", "decimal(18,6)", "可空"]]}
        self.detail += "## 字段定义\n"
        prefix = self.detail
        self.detail += table
        self.assertEqual(self.errors([rule]), [])
        for broken in (table.replace("NN", "可空").replace("18,6) | 可空", "18,6) | NN"),
                       table.replace("weight", "actual_weight"), table.replace("18,6", "18,3"),
                       "```md\n" + table + "```", "<!--\n" + table + "-->",
                       "## 历史版本\n" + table, table.split("\n", 2)[2], table + "\n" + table):
            self.detail = prefix + broken
            with self.subTest(broken=broken):
                self.assertTrue(self.errors([rule]))

    def test_contract_rows_preserve_escaped_pipes_and_ignore_example_tables(self):
        table = ("| 方法 | 路径 | 权限 |\n| --- | --- | --- |\n"
                 "| POST | /batches/split | OWNER\\|ADMIN |\n")
        rule = {"file": "详设.md", "section": "访问",
                "rows": [["POST", "/batches/split", "OWNER|ADMIN"]]}
        self.detail += "## 访问\n~~~~md\n" + table + "~~~~\n" + table
        self.assertEqual(self.errors([rule]), [])
        self.detail = self.detail.removesuffix(table) + table.replace(r"\|", "|")
        self.assertTrue(self.errors([rule]))

    def test_contract_rules_reject_ambiguous_or_invalid_rows(self):
        base = dict(self.rules[2])
        for bad in ([], None, [[]], "a", [["id"]], [[None, 1]], [["id", " "]], ["id", "NN"]):
            self.assertTrue(self.errors([dict(base, rows=bad)]))
        self.assertTrue(self.errors([dict(base, rows=[["a", "b"]], diagram="flowchart")]))

    def test_selection_examples_distinguish_promised_result_from_implementation(self):
        examples = ROOT / "tests/examples"
        self.arch = (examples / "architecture-example.md").read_text(encoding="utf-8")
        self.detail = (examples / "design-example.md").read_text(encoding="utf-8")
        # Check this scenario's failure semantics without prescribing headings or diagrams.
        overview = {"file": "概要.md", "scope": "document", "relations": [
            {"when": ["读取失败"], "expect": ["只返回错误"], "reject": ["仍返回已选项"]}]}
        detail = {"file": "详设.md", "section_id": "DET-01", "relations": [
            {"when": ["读取失败"], "expect": ["返回原错误", "传回原错误"],
             "reject": ["退出循环", "返回已选项"]}]}
        self.assertEqual(self.errors([overview, detail]), [])
        self.detail = self.detail.replace("直接返回原错误", "传回原错误")
        self.assertEqual(self.errors([detail]), [])
        self.detail = self.detail.replace("传回原错误", "退出循环")
        self.assertTrue(self.errors([detail]))
        self.assertEqual(self.errors([overview]), [])
        self.arch = self.arch.replace("读取失败只返回错误", "读取失败仍返回已选项")
        self.assertTrue(self.errors([overview]))

    def test_sequence_checks_order_inside_diagram_only(self):
        self.arch = self.arch.split("## 模块任务")[0]
        self.arch += "先记录 后通知\n```mermaid\nsequenceDiagram\nA->>B: 先记录\nB->>C: 后通知\n```\n"
        rule = dict(self.rules[0], diagram="sequenceDiagram", requires=[], ordered=["先记录", "后通知"])
        self.assertEqual(self.errors([rule]), [])
        self.arch = self.arch.replace("A->>B: 先记录", "A->>B: 其他动作")
        self.assertTrue(self.errors([rule]))


if __name__ == "__main__":
    unittest.main()
