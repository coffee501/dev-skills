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
        for topic in ("关联对象", "停用", "既有关联", "部分提交", "原文件顺序", "提交顺序", "并发修改"):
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

    def test_acceptance_preserves_independent_results_and_trace(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        acceptance = outline.split("### 10.1 ", 1)[1].split("## 11.", 1)[0]
        for topic in ("独立通过或失败", "原编号", "映射", "跨功能"):
            with self.subTest(topic=topic):
                self.assertIn(topic, acceptance)

    def test_reading_path_and_trace_scope(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        chapters = re.split(r"(?m)^## (?:\d+\.|附录 [ABC] )", outline)
        self.assertEqual(len(chapters), 1 + 11 + 3)
        for chapter, terms in (
            (5, ("就近链接", "规则", "验收")),
            (6, ("单条规则", "组合")),
            (10, ("验收目标", "全部子项", "具体子项")),
            (11, ("原问题号", "去向")),
        ):
            with self.subTest(chapter=chapter):
                for term in terms:
                    self.assertIn(term, chapters[chapter])

    def test_acceptance_and_trace_table_layouts(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        chapter = outline.split("## 10. ", 1)[1].split("## 11. ", 1)[0]
        self.assertEqual(re.findall(r"^### (.+)$", chapter, re.M),
                         ["10.1 验收标准", "10.2 需求追踪矩阵"])
        acceptance, trace = chapter.split("### 10.2 ", 1)
        self.assertIn("| 验收编号 | 验收场景 | 前置条件与操作 | 预期结果 |", acceptance)
        views = re.split(r"^#### 10\.2\.\d+ ", trace, flags=re.M)[1:]
        self.assertEqual(len(views), 3)
        for section, (name, header) in zip(views, (
            ("功能需求追踪", "| 需求编号 | 功能名称 | 关联业务规则 | 核心验收 | 待确认事项 |"),
            ("业务规则与验收覆盖", "| 业务规则 | 适用功能 | 关联验收标准 |"),
            ("跨功能约束与验收", "| 约束及依据 | 影响功能或业务场景 | 关联验收标准 |"),
        )):
            with self.subTest(view=name):
                self.assertTrue(section.startswith(name))
                self.assertIn(header, section)

    def test_markdown_navigation_uses_visible_headings(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        navigation = outline.split("## 1. ", 1)[0]
        for term in ("Markdown 标题", "HTML 锚点", "同一标题", "原编号"):
            self.assertIn(term, navigation)
        self.assertNotRegex(outline, r"(?i)<a\s+(?:id|name)\s*=")

    def test_grouped_trace_examples_preserve_entry_pairs(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        chapter = outline.split("### 10.1 ", 1)[1].split("## 11. ", 1)[0]
        acceptance, trace = chapter.split("### 10.2 ", 1)
        expected = {
            "10.2.2": {"新增关联": "AC-003-01", "批量导入": "AC-003-02"},
            "10.2.3": {"新增关联": "AC-011-01", "批量导入": "AC-011-02"},
        }
        for view, pairs in expected.items():
            with self.subTest(view=view):
                example = trace.split("#### " + view, 1)[1].split("\n#### ", 1)[0]
                rows = [line.strip("|").split("|") for line in example.splitlines()
                        if line.startswith("|") and "AC-" in line]
                self.assertEqual(len(rows), len(pairs))
                self.assertTrue(rows[0][0].strip())
                self.assertFalse(rows[1][0].strip())
                actual = {entry.strip(): ac.strip() for _, entry, ac in rows}
                self.assertEqual(actual, pairs)
                for ac in actual.values():
                    self.assertIn(f"| {ac} |", acceptance)

    def test_ac_numbering_and_coverage_boundaries(self):
        outline = (ROOT / "references/outline.md").read_text("utf8")
        acceptance, trace = outline.split("### 10.1 ", 1)[1].split("### 10.2 ", 1)
        for term in ("统一使用 AC", "旧标识", "已废止", "未决"):
            self.assertIn(term, acceptance)
        for term in ("按入口拆行", "反查", "全部子项", "具体子项"):
            self.assertIn(term, trace.split("## 11. ", 1)[0])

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
