"""Check decision and delivery guidance without prescribing document layout."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class DecisionBoundaries(unittest.TestCase):
    def check_terms(self, path, *terms):
        text = (ROOT / path).read_text(encoding="utf8")
        for term in terms:
            with self.subTest(path=path, term=term):
                self.assertIn(term, text)
        return text

    def test_direct_decisions(self):
        self.check_terms("dev-req/SKILL.md", "继承", "去重", "人工裁决",
                         "证据缺口", "逐笔审批", "默认结果", "解除条件")

    def test_scoped_design_and_evidence_reuse(self):
        for name, detail in (("dev-test", "AUT Ready"), ("dev-fia", "ConditionallyReady")):
            with self.subTest(name=name):
                skill = self.check_terms(f"{name}/SKILL.md", "仅补", "版本")
                if detail:
                    self.assertIn("references/delivery.md", skill)
                    self.check_terms(f"{name}/references/delivery.md", detail)
                    self.assertLess(len(skill), 2800)

        self.check_terms("dev-ctx/SKILL.md", "rule-reconciliation.md", "dev-spec", "dev-req")

    def test_evidence_boundaries(self):
        for skill in ("spec", "val"):
            self.check_terms(f"dev-{skill}/SKILL.md", "用户陈述", "实际读取",
                             "实际执行", "推断", "未见", "错配")

    def test_shared_skill_scope(self):
        target = "dev-orch/references/document-header.md"
        for path, prefix in (("README.md", ""), ("dev-req/SKILL.md", "../")):
            self.check_terms(path, f"[技能通用性原则]({prefix}{target})")
            self.assertEqual((ROOT / path).parent.joinpath(prefix, target).resolve(), ROOT / target)
        # Both links open the first section without relying on a renderer-specific heading ID.
        guide = self.check_terms(target, "当前项目", "测试项目", "不得作为")
        first_section = next(line for line in guide.splitlines() if line.startswith("## "))
        self.assertEqual(first_section, "## 技能通用性原则")

    def test_run_context_uses_project_inputs(self):
        guide = (ROOT / "dev-spec/references/prepare-bundle.md").read_text(encoding="utf8")
        commands = [part for part in guide.split("`")[1::2] if "--run-context" in part]
        self.assertTrue(commands)
        for command in commands:
            args = command.split()
            self.assertIn("--path", args)
            for index, arg in enumerate(args):
                if arg == "--path":
                    self.assertRegex(args[index + 1], r'^"<[^>]+>"$')

    def test_shared_document_guidance(self):
        self.check_terms("README.md", "[文档产物设计原则](dev-orch/references/document-header.md)")
        self.check_terms("dev-orch/references/document-header.md",
                         "## 文档写作核心原则", "## 通用表达原则", "清晰优先于去重，业务完整性优先于篇幅精简",
                         "预期本身", "遗漏", "矛盾", "偏差",
                         "允许必要的重复", "保持口径一致",
                         "沿用原编号", "REQ-Q-", "HLD-Q-", "LLD-Q-", "TEST-Q-",
                         "证据缺口", "人工决策", "未确认")

    def test_change_history_has_one_shared_definition(self):
        target = "dev-orch/references/document-header.md"
        guide = (ROOT / target).read_text(encoding="utf8")
        _, history = guide.split("\n## 更改记录\n")
        columns = "| 文档版本 | 更改日期 | 更改范围 | 更改内容 | 更改依据 |"
        self.assertEqual(history.count(columns), 1)
        for term in ("首版", "草案", "最后一节", "所有附录之后", "合册", "分册",
                     "保留历史", "不补造", "不追加", "更新日期"):
            self.assertIn(term, history)
        for path in ("dev-req/SKILL.md", "dev-dsn/SKILL.md", "dev-test/SKILL.md",
                     "dev-req/references/outline.md", "dev-dsn/references/architecture-outline.md",
                     "dev-dsn/references/outline.md", "dev-test/references/outline.md"):
            with self.subTest(path=path):
                text = (ROOT / path).read_text(encoding="utf8")
                prefix = "../" if path.endswith("SKILL.md") else "../../"
                self.assertIn(f"更改记录规范]({prefix}{target})", text)
                self.assertNotIn(columns, text)
                self.assertNotRegex(text, r"(?m)^#+ 更改记录$")

    def test_pre_coding_guidance_is_scoped_by_purpose(self):
        guide = (ROOT / "dev-orch/references/document-header.md").read_text(encoding="utf8")
        scope = guide.split("## 文档产物设计原则", 1)[1].split("\n## ", 1)[0]
        for term in ("AI 与开发者", "编码前", "实现方向", "混合文档", "修复方案",
                     "代码评审报告", "状态记录", "各自职责"):
            with self.subTest(term=term):
                self.assertIn(term, scope)
        self.assertNotIn("所有面向用户的交付文档", scope)
        self.check_terms("dev-fix/references/report-contract.md", "修复方案", "实际改动", "观察结果")
        self.check_terms("dev-impl/references/outline.md", "实际修改", "本地检查")
        self.check_terms("dev-cr/references/outline.md", "评审结论", "证据", "限制")
        self.check_terms("dev-val/references/outline.md", "实际观察", "证据", "未验证范围")

    def test_delivery_guides_keep_decisions_in_context(self):
        # Avoid prescribing a common report layout across different stages.
        for path, obsolete in (
            ("ctx/references/outline.md", "同一条业务逻辑在最相关的章节写一次"),
            ("req/references/outline.md", "未决结果只引用原问题号"),
            ("fix/references/report-contract.md", "保留全部章节"),
        ):
            with self.subTest(path=path):
                self.assertNotIn(obsolete, (ROOT / f"dev-{path}").read_text(encoding="utf8"))

    def test_requirement_trace(self):
        contract = self.check_terms("dev-req/references/output-contracts.md",
                                    "每条核心规则至少关联一条验收标准", "未解决 P0", "outline.md")
        self.assertNotIn("默认隐藏", contract)
        self.check_terms("dev-req/references/outline.md", "CHG", "权限", "异常", "验收标准", "待确认")

    def test_project_variants_have_an_evidence_path(self):
        # Follow a non-Git source from diagnosis through evidence and rule binding.
        self.check_terms("dev-fix/references/root-cause-analysis.md", "非 Git", "快照")
        self.check_terms("dev-fix/templates/fix-report.md", "配置键", "快照")
        self.check_terms("dev-val/references/execution-model.md", "人工执行", "commands")
        for path in ("dev-orch/references/rule-impact.md", "dev-spec/references/rule-library.md",
                     "dev-val/references/output-contracts.md"):
            self.check_terms(path, "external_snapshot", "rule_library_version")

    def test_non_request_response_contracts(self):
        for name in ("delivery", "outline"):
            self.check_terms(f"dev-fia/references/{name}.md", "GraphQL", "RPC", "事件")
        self.check_terms("dev-fia/references/readiness-checklist.md", "不适用", "未知")

    def test_change_report(self):
        self.check_terms("dev-spec/SKILL.md", "references/change-report.md")
        self.check_terms("dev-spec/references/change-report.md", "原规则", "新规则",
                         "验收场景", "仅预览", "已合入", "归档", "已废止")


if __name__ == "__main__":
    unittest.main()
