from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent


class DevReqContractTests(unittest.TestCase):
    def test_core_workflow_precedes_delivery_rules(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text("utf8")
        workflow = skill.split("# Dev ", 1)[1].split("../dev-orch/", 1)[0]
        for term in ('业务目标', '反例', '验收标准'):
            self.assertIn(term, workflow)

    def test_routine_execution_and_reuse(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
        for term in ['只更新受影响', '复用有效证据', 'Given / When / Then']:
            self.assertIn(term, skill)

    def test_incremental_handoff_keeps_both_branches_on_the_same_inputs(self) -> None:
        contract = (ROOT / "references/output-contracts.md").read_text("utf8")
        handoff = contract.split("## 下游交接", 1)[1]
        self.assertRegex(handoff, r"G1.*同时.*同一版本.*REQ/RULE/AC.*互不依赖")
        self.assertRegex(handoff, r"按模块.*变化.*保持项.*契约证据")
        self.assertRegex(handoff, r"未决问题.*原号.*依赖.*解除条件.*已解决.*确认依据")

    def test_flow_changes_reach_spec_and_both_design_branches(self) -> None:
        skill = (ROOT / "SKILL.md").read_text("utf8").split("## 规则核对与交付", 1)[1]
        self.assertRegex(skill, r"处理顺序.*交接条件.*Changed")
        self.assertIn("[规则增量交付](references/output-contracts.md)", skill)
        contract = (ROOT / "references/output-contracts.md").read_text("utf8")
        increment, downstream = contract.split("## 规则增量交付", 1)[1].split("## 下游交接", 1)
        for term in ("变更前", "变更后", "保留的分支", "共享规则", "交接条件", "RULE", "AC"):
            with self.subTest(term=term):
                self.assertIn(term, increment)
        self.assertIn("受影响路径", downstream)

    def test_existing_paths_are_evidence_for_confirmation_only(self) -> None:
        biz = (SUITE_ROOT / "dev-biz/SKILL.md").read_text("utf8")
        handoff = next(line for line in biz.splitlines() if "补录业务规则库" in line)
        for term in ("交接条件", "未覆盖路径", "来源", "候选", "dev-req", "确认"):
            self.assertIn(term, handoff)
        self.assertIn("不自行写库", biz)

    def test_fia_can_reference_confirmed_business_semantics(self) -> None:
        contract = (ROOT / "references/output-contracts.md").read_text(encoding="utf-8")
        handoff = next((line for line in contract.splitlines() if "dev-fia" in line), "")
        for term in ("按需", "已确认", "REQ/RULE/AC", "版本", "用户可见", "不能替代业务确认"):
            self.assertIn(term, handoff)

    def test_analysis_covers_six_questions_without_a_question_quota(self):
        framework = (ROOT / "references/requirement-framework.md").read_text("utf8")
        for topic in ("需求主体", "场景与上下文", "问题与动机", "目标与期望结果", "功能、行为与边界", "约束与验收"):
            with self.subTest(topic=topic):
                self.assertIn(topic, framework)
        skill = (ROOT / "SKILL.md").read_text("utf8")
        self.assertNotIn("三至五个问题", skill)

    def test_writing_guidance_covers_developer_decisions(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        for topic in ("取值时点", "部分成功", "结果未知", "权限失效", "在途业务", "需求追踪矩阵"):
            with self.subTest(topic=topic):
                self.assertIn(topic, outline)

    def test_change_and_baseline_scope_are_explicit(self):
        contract = (ROOT / "references/output-contracts.md").read_text("utf8")
        for topic in ("未受影响", "解除条件", "确认依据", "未解决 P0", "每条核心规则至少关联一条验收标准"):
            with self.subTest(topic=topic):
                self.assertIn(topic, contract)

    def test_rule_analysis_distinguishes_lifecycle_entry_and_batch_order(self):
        framework = (ROOT / "references/requirement-framework.md").read_text("utf8")
        for topic in ("关联对象", "既有关联", "生效时点", "实际入口", "生效单位", "提交范围", "优先顺序", "并发修改"):
            with self.subTest(topic=topic):
                self.assertIn(topic, framework)

    def test_review_distinguishes_business_decisions_from_delivery_gaps(self):
        contract = (ROOT / "references/output-contracts.md").read_text("utf8")
        for topic in ("需求缺口", "设计缺口", "实现偏差", "证据缺口", "保留已确认要求"):
            with self.subTest(topic=topic):
                self.assertIn(topic, contract)

    def test_resolve_evidence_before_opening_decisions(self):
        skill = (ROOT / "SKILL.md").read_text("utf8")
        management = skill.split("## 管理确认问题", 1)[1].split("## 追踪与验收", 1)[0]
        self.assertIn("唯一结论", management)
        framework = (ROOT / "references/requirement-framework.md").read_text("utf8")
        for topic in ("关联需求", "项目规范", "可达", "反例", "风险"):
            with self.subTest(topic=topic):
                self.assertIn(topic, framework)

    def test_blocking_needs_a_specific_dependency(self):
        contract = (ROOT / "references/output-contracts.md").read_text("utf8")
        for topic in ("人工决策", "优先级", "无法继续", "非阻塞", "解除条件", "原编号"):
            with self.subTest(topic=topic):
                self.assertIn(topic, contract)
        self.assertNotIn("缺少依据时列为待确认", (ROOT / "references/requirement-framework.md").read_text("utf8"))

    def test_baseline_topics_and_chapter_references(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        headings = re.findall(r"^## (.+)$", outline, re.M)
        for topic in (
            "0. 产物信息", "1. 背景、目标与范围", "2. 角色、场景与业务对象",
            "3. 业务流程、状态与异常结果", "4. 功能需求（REQ）",
            "5. 业务规则与数据要求（RULE）", "6. 权限与数据范围",
            "7. 集成、质量与兼容约束", "8. 验收标准（AC）",
            "9. 冲突、待确认项与基线结论",
        ):
            self.assertIn(topic, headings)
        numbers = [heading.split(".", 1)[0] for heading in headings if re.match(r"\d+\.", heading)]
        self.assertEqual(len(set(numbers)), len(numbers))
        for path in ("SKILL.md", "references/output-contracts.md", "references/outline.md"):
            for number in re.findall(r"第\s*(\d+)\s*章", (ROOT / path).read_text("utf8")):
                self.assertIn(number, numbers, path)

    def test_change_history_is_fixed_in_chapter_zero(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        front = outline.split("## 0. 产物信息", 1)[1].split("## 1. ", 1)[0]
        self.assertEqual(re.findall(r"^### 更改记录$", front, re.M), ["### 更改记录"])
        self.assertIn("文档基本信息 → 待确认事项 → 更改记录 → 目录", front)
        self.assertIn("| 文档版本 | 更改日期 | 更改范围 | 更改内容 | 更改依据 |", front)
        for term in ("首版", "保留历史", "不重复追加", "不补造"):
            self.assertIn(term, front)
        self.assertIn("更改记录", (ROOT / "SKILL.md").read_text("utf8"))

    def test_main_flow_can_be_read_on_its_own(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        flow = outline.split("### 3.1 主流程", 1)[1].split("### 3.2 ", 1)[0]
        for term in ("独立阅读", "不固定步骤数量", "必要的业务信息", "生成时点",
                     "剩余量", "跳过", "完成条件", "未决"):
            with self.subTest(term=term):
                self.assertIn(term, flow)
        contract = (ROOT / "references/output-contracts.md").read_text("utf8")
        self.assertIn("只读 3.1", contract)
        self.assertNotIn("其他位置只写本节新增的信息", contract)
        self.assertNotIn("每项事实只在一处完整定义，其他位置引用", outline)

    def test_main_flow_reading_order(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        flow = outline.split("### 3.1 主流程", 1)[1].split("### 3.2 ", 1)[0]
        for term in ("连续", "独立路径", "并行", "汇合", "阅读顺序"):
            with self.subTest(term=term):
                self.assertIn(term, flow)
        contract = (ROOT / "references/output-contracts.md").read_text("utf8")
        self.assertIn("不点击链接", contract)
        self.assertIn("无关路径", contract)

    def test_object_paths_example_covers_decisions_and_results(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        section = outline.split("### 3.2 ", 1)[1].split("### 3.3 ", 1)[0]
        table = section.split("\n|", 1)[1].split("\n\n", 1)[0].splitlines()
        columns = [cell.strip() for cell in table[0].strip("|").split("|")]
        for topic in ("业务操作", "操作入口", "输入对象与前置条件", "处理规则", "生成与变更结果"):
            self.assertIn(topic, columns)
        self.assertTrue(table[2:])
        for row in table[1:]:
            self.assertEqual(len(row.strip("|").split("|")), len(columns), row)
        for term in ("历史", "保持不变", "不固定分组数量和表格行数", "关联", "恢复"):
            self.assertIn(term, section)
        contract = (ROOT / "references/output-contracts.md").read_text("utf8")
        self.assertIn("只读 3.2", contract)

    def test_object_paths_follow_the_current_scope(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        section = outline.split("### 3.2 ", 1)[1].split("### 3.3 ", 1)[0]
        for term in ("当前需求", "只读查询", "数量变化示例", "不预设"):
            self.assertIn(term, section)

    def test_feature_selection_is_scoped_to_the_request(self):
        framework = (ROOT / "references/requirement-framework.md").read_text("utf8")
        for name in ("SKILL.md", "references/output-contracts.md", "references/outline.md"):
            text = (ROOT / name).read_text("utf8")
            self.assertIn("需求特征", text, name)
        for topic in ("可组合", "不适用", "依据不足", "计算", "补跑", "乱序", "迁移", "统计口径"):
            with self.subTest(topic=topic):
                self.assertIn(topic, framework)

    def test_behavior_cases_have_distinct_ids_and_cover_different_scopes(self):
        cases = json.loads((ROOT / "tests/behavior-cases.json").read_text("utf8"))["cases"]
        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        tagged = [case for case in cases if case.get("features")]
        for case in tagged:
            with self.subTest(case=case["id"]):
                self.assertTrue(case["request"].strip())
                self.assertTrue(case["expected_invariants"])
                self.assertTrue(case["forbidden_outcomes"])
        scopes = {tag for case in tagged for tag in case["features"]}
        self.assertTrue(any({"schedule", "event"} <= set(case["features"]) for case in tagged))
        self.assertTrue({"read-only", "state", "association", "history", "batch", "quantity",
                         "calculation", "schedule", "event", "migration"} <= scopes)

    def test_quantity_example_reconciles_each_stage(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        section = outline.split("### 3.2 ", 1)[1].split("### 3.3 ", 1)[0]
        example = section.split("**数量变化示例", 1)[1]
        # This example carries the last remainder into the next stage.
        stages = [row for row in example.splitlines() if row.startswith("|")][2:]
        self.assertTrue(stages)
        previous = None
        for row in stages:
            equation = re.search(r"`(\d+)\s*=\s*(\d+)\s*\+\s*(\d+)`", row)
            self.assertIsNotNone(equation, row)
            initial, completed, remaining = map(int, equation.groups())
            if previous is not None:
                self.assertEqual(initial, previous, row)
            self.assertEqual(initial, completed + remaining, row)
            self.assertTrue(row.strip("|").split("|")[-1].strip(), row)
            previous = remaining

    def test_reading_path_and_trace_scope(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        chapters = {int(number): body for number, body in
                    re.findall(r"^## (\d+)\. (.*?)(?=^## |\Z)", outline, re.M | re.S)}
        for chapter, terms in (
            (0, ("公共头部", "待确认事项")),
            (2, ("场景矩阵", "数量关系")),
            (3, ("生成与变更路径", "逆向流程", "结果未知")),
            (4, ("按业务模块", "就近链接", "规则", "验收")),
            (5, ("来源", "组合")),
            (8, ("独立通过或失败", "原编号", "历史映射", "跨功能")),
            (9, ("原问题号", "去向", "解除条件")),
        ):
            with self.subTest(chapter=chapter):
                for term in terms:
                    self.assertIn(term, chapters[chapter])

    def test_module_and_acceptance_table_layouts(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        self.assertIn("| 编号 | 需求 | 触发/规则 | 可观察结果 |", outline)
        chapter = outline.split("## 8. ", 1)[1].split("## 9. ", 1)[0]
        for topic in ("8.1 正常/拒绝/边界覆盖说明", "8.2 追踪表（AC → REQ/RULE）"):
            self.assertIn(topic, re.findall(r"^### (.+)$", chapter, re.M))
        self.assertIn("| 验收编号 | 验收场景 | 前置条件与操作 | 预期结果 |", chapter)
        self.assertIn("| AC | 追踪 |", chapter)

    def test_markdown_navigation_uses_visible_headings(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        navigation = outline.split("## 1. ", 1)[0]
        for term in ("Markdown 标题", "HTML 锚点", "同一标题", "原编号"):
            self.assertIn(term, navigation)
        self.assertNotRegex(outline, r"(?i)<a\s+(?:id|name)\s*=")

    def test_compact_trace_example_preserves_entry_pairs(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        chapter = outline.split("## 8. ", 1)[1].split("## 9. ", 1)[0]
        acceptance, trace = chapter.split("### 8.2 ", 1)
        # In the worked example, scenario names identify the action and its constraint.
        # Infer the intended links from their definitions, independently of the trace rows.
        def table_rows(text, prefix):
            return re.findall(rf"^\| ({prefix}-[\d-]+) \| ([^|]+?) \|", text, re.M)

        requirements = table_rows(outline.split("## 4. ", 1)[1].split("## 5. ", 1)[0], "REQ")
        rules = table_rows(outline.split("## 5. ", 1)[1].split("## 6. ", 1)[0], "RULE")
        references = [(key, value.split("。", 1)[0]) for key, value in rules]
        references += [("§" + title, title.split(" ", 1)[1])
                       for title in re.findall(r"^### (6\.\d+ .+)$", outline, re.M)]
        scenarios = table_rows(acceptance, "AC")
        rows = table_rows(trace, "AC")
        self.assertTrue(requirements and rules and scenarios)
        self.assertCountEqual([key for key, _ in scenarios], [key for key, _ in rows])
        self.assertEqual(len(dict(rows)), len(rows))
        links = dict(rows)
        for key, scenario in scenarios:
            with self.subTest(ac=key):
                entries = [ref for ref, name in requirements if name in scenario]
                constraints = [ref for ref, name in references if name in scenario]
                self.assertTrue(entries and constraints, scenario)
                self.assertCountEqual(links[key].split("、"), entries + constraints)
        for ref, _ in requirements + rules:
            self.assertTrue(any(ref in row.split("、") for row in links.values()), ref)

    def test_ac_numbering_and_coverage_boundaries(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        acceptance, trace = outline.split("## 8. ", 1)[1].split("### 8.2 ", 1)
        for term in ("统一使用 AC", "旧标识", "已废止", "未决"):
            self.assertIn(term, acceptance)
        for term in ("按入口拆行", "反查", "全部子项", "具体子项"):
            self.assertIn(term, trace.split("## 9. ", 1)[0])

    def test_negative_activation_boundary_is_semantic_not_phrase_dependent(self) -> None:
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = re.match(r"\A---\n(?P<body>.*?)\n---\n", skill, re.DOTALL)
        self.assertIsNotNone(frontmatter)
        description = re.search(r'(?m)^description:\s*"?(.*?)"?\s*$', frontmatter.group("body"))
        self.assertIsNotNone(description)
        for excluded in ("一般代码理解", "调试", "重构", "实现审查", "代码评审", "架构分析"):
            self.assertIn(excluded, description.group(1))

    def test_negative_behavior_case_prevents_requirement_misrouting(self) -> None:
        document = json.loads((ROOT / "tests" / "behavior-cases.json").read_text(encoding="utf-8"))
        cases = {case["id"]: case for case in document["cases"]}
        case = cases["negative-general-code-debugging"]
        self.assertEqual(case["mode"], "negative-trigger")
        self.assertIn("dev-req is not selected solely for debugging", case["expected_invariants"])
        self.assertIn("formal REQ RULE or AC identifiers", case["forbidden_outcomes"])

    def test_markdown_links_resolve_inside_suite(self) -> None:
        for path in ROOT.rglob("*.md"):
            for target in re.findall(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)", path.read_text(encoding="utf-8")):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target):
                    continue
                resolved = (path.parent / target).resolve()
                self.assertTrue(resolved.is_relative_to(SUITE_ROOT.resolve()), f"link escapes suite: {path} -> {target}")
                self.assertTrue(resolved.exists(), f"broken link: {path} -> {target}")


if __name__ == "__main__":
    unittest.main()
