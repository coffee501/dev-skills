from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent


class DevSpecContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        cls.library = (ROOT / "references" / "rule-library.md").read_text(encoding="utf-8")

    def test_backfill_links_to_context_and_requirements(self) -> None:
        for skill in ("dev-ctx", "dev-req"):
            reference = f"../{skill}/SKILL.md"
            self.assertIn(f"]({reference})", self.skill)
            self.assertTrue((ROOT / reference).is_file())

    def test_efficiency_and_safety(self):
        for term in ['只读查询', '复用有效绑定', '沿用同一份', 'references/merge-workflow.md']:
            self.assertIn(term, self.skill)
        detail = (Path(__file__).resolve().parents[1] / "references/merge-workflow.md").read_text(encoding="utf-8")
        for term in ['validate_rule_merge.py', '--gate', 'impact_assessment', '--write']:
            self.assertIn(term, detail)

    def test_rule_preflight_is_scoped_to_merge_candidates(self) -> None:
        guide = (ROOT / "references" / "prepare-bundle.md").read_text(encoding="utf-8")
        self.assertIn("--run-context", guide)
        self.assertIn("Changed", guide)
        self.assertIn("ReadyForMerge", guide)
        for name in ("dev-impl", "dev-val"):
            text = (SUITE_ROOT / name / "SKILL.md").read_text(encoding="utf-8")
            with self.subTest(skill=name):
                self.assertNotIn("prepare_rule_bundle.py", text)
                for term in ("rule-impact.md", "Changed", "Unchanged", "Unknown", "Disabled", "普通验证"):
                    self.assertIn(term, text, term)

    def test_rule_documents_use_project_root_rules_directory(self) -> None:
        for document in (self.skill, self.library):
            self.assertIn(".rules/README.md", document)
            self.assertIn(".rules/changes/", document)
        for path in ("capabilities/<能力>/rules.md", "changes/<archive-id>.md", "releases/<release-id>.json"):
            self.assertIn(".rules/" + path, self.library)

    def test_constraint_scope_and_unlabeled_requirements(self) -> None:
        scope = self.library.partition("## 业务约束的收录范围")[2].split("\n## ", 1)[0]
        for term in ("业务结果", "默认值", "实现细节", "未确认", "不要求虚构流程"):
            self.assertIn(term, scope)
        handoff = (SUITE_ROOT / "dev-req/references/output-contracts.md").read_text(
            encoding="utf-8"
        ).partition("## 规则增量交付")[2]
        for term in ("未单独编号", "原文位置", "版本化 AC"):
            self.assertIn(term, handoff)

    def test_query_constraints_have_a_non_sequential_example(self) -> None:
        example = (ROOT / "references/library-example.md").read_text(encoding="utf-8")
        query = example.partition("## 订单查询")[2].split("\n## ", 1)[0]
        for term in ("本人", "默认", "明确指定", "RULE-", "REQ-", "AC-"):
            self.assertIn(term, query)

    def test_flow_queries_and_rule_ownership(self) -> None:
        self.assertIn("[业务流程与规则](references/rule-library.md)", self.skill)
        self.assertIn("按流程查询", self.skill)
        section = self.library.partition("## 业务流程与规则")[2].split("\n## ", 1)[0]
        for term in ("入口", "业务结果", "交接", "等待", "共享规则", "反查", "决策表", "旧库"):
            with self.subTest(term=term):
                self.assertIn(term, section)

    def test_organization_applies_before_proposal_and_during_merge(self) -> None:
        self.assertIn("先核对归属", self.skill)
        section = self.library.partition("## 业务流程与规则")[2].split("\n## ", 1)[0]
        for term in ("业务全貌", "已有能力", "独立的业务目标", "生命周期", "互斥", "优先级", "无需另建"):
            with self.subTest(term=term):
                self.assertIn(term, section)
        workflow = (ROOT / "references/merge-workflow.md").read_text(encoding="utf-8")
        checks = workflow.partition("## 合入检查")[2].split("\n## ", 1)[0]
        for term in ("重复定义", "跨流程", "反查"):
            self.assertIn(term, checks)

    def test_evolved_example_is_navigable_without_change_history(self) -> None:
        self.assertIn("(library-example.md)", self.library)
        example = (ROOT / "references/library-example.md").read_text(encoding="utf-8")
        current, separator, history = example.partition("## 演进说明")
        self.assertTrue(separator)
        self.assertIn("30 分钟", history)
        self.assertNotIn("30 分钟", current)
        sections = dict(re.findall(r"^## (.+?)\n([\s\S]*?)(?=^## |\Z)", current, re.M))
        for source, target in (("业务全貌", "订单办理"), ("订单办理", "释放占用"),
                               ("释放占用", "订单办理")):
            self.assertIn(f"](#{target})", sections[source])
        for anchor in re.findall(r"\]\(#([^)]+)\)", current):
            self.assertIn(anchor, sections)
        for term in ("15 分钟", "已支付", "主动取消", "超时关闭", "RULE-017"):
            self.assertIn(term, sections["订单办理"])
        self.assertIn("RULE-018", sections["订单办理"])
        self.assertIn("RULE-018", sections["释放占用"])

    def test_flow_delta_survives_proposal_and_merge(self) -> None:
        impact = (SUITE_ROOT / "dev-orch/references/rule-impact.md").read_text(encoding="utf-8")
        workflow = (ROOT / "references/merge-workflow.md").read_text(encoding="utf-8")
        for text, terms in (
            (impact, ("执行顺序", "交接条件", "Changed", "行为等价")),
            (self.library, ("保留路径", "废止", "提案", "entry_scope", "版本化 AC")),
            (workflow, ("拟合入", "写入后", "回读", "保留路径", "result_locations",
                        "guard_results.index", "不得宣称")),
        ):
            for term in terms:
                with self.subTest(term=term):
                    self.assertIn(term, text)

    def test_merge_requires_current_pass_for_the_same_increment_scope(self) -> None:
        for text in (self.skill, self.library):
            self.assertIn("同一候选", text)
            self.assertTrue(
                "同一规则增量版本" in text or "同一增量版本" in text,
                "missing increment identity",
            )
            self.assertTrue(
                "同一条目范围" in text or "同一范围" in text,
                "missing scope identity",
            )
            self.assertIn("有效的 `Pass`", text)
            self.assertIn("范围受限的例外", text)

    def test_unauthorized_failed_or_expired_evidence_cannot_merge(self) -> None:
        self.assertIn("未授权的 `Fail`、`Blocked`、`Expired`", self.library)
        self.assertIn("候选、增量或验证范围变化后的旧结论均阻塞合入", self.library)
        self.assertIn("失败或仅部分写入", self.library)
        self.assertNotIn("实现变更还需要适用的验证结论或项目明确认可的例外", self.skill)

    def test_old_release_can_resolve_backfilled_rules_without_mutating_tags(self) -> None:
        self.assertIn("releases/<release-id>.json", self.library)
        for field in ("发布版本", "渠道和启用范围", "不可变的规则文档提交", "适用规则或能力范围", "发布依据"):
            self.assertIn(field, self.library)
        self.assertIn("后补的存量规则通过映射关联到旧发布版本", self.library)
        self.assertIn("不改写旧标签或旧映射", self.library)
        self.assertIn("若旧标签中没有规则正文", self.library)
        self.assertIn("`release-v1` 仍可按映射查询为 30 分钟", self.library)
        self.assertIn("未发布的开发候选按候选规则版本查询为 15 分钟", self.library)

    def test_archive_identity_is_unique_and_pending_change_is_only_an_alias(self) -> None:
        self.assertIn("changes/<archive-id>.md", self.library)
        self.assertNotIn("changes/<CHG>.md", self.library)
        pattern = re.compile(r"归档文件使用项目内唯一 `archive-id` 命名并记录该身份及其版本")
        self.assertRegex(self.library, pattern)
        for token in (
            "有权威 `CHG` 时优先使用其身份",
            "只有 `CHG-PENDING-*` 时分配并持久化项目范围身份",
            "记录基准、候选和增量身份",
            "`CHG` 仅作为记录字段或别名",
            "平行会话产生相同临时编号时不会覆盖既有记录",
        ):
            self.assertIn(token, self.library)

    def test_merge_and_release_mapping_contracts_are_operational(self) -> None:
        workflow = (SUITE_ROOT / "docs" / "workflow.md").read_text(encoding="utf-8")
        for token in (
            "合入完成复核必须显式传入 `--gate`",
            "普通 8.x `GATE` 的 `target_results` 与 `validation_targets` 按集合核对",
            "归档 `gate_ref` 和 `evidence_refs` 必须解析到该精确版本门禁及其证据",
        ):
            self.assertIn(token, workflow)
        for token in (
            "归档 `evidence_refs` 必须与该门禁的证据集合一致且无重复",
            "--gate GATE.json --evidence EVD-001.json",
            "release-rule-mapping",
            "validate_release_mappings.py --repository <目标项目根目录>",
            "不接受 `HEAD`、分支、标签",
            "完全一致的幂等重复映射",
            "并允许空 `release_evidence`",
        ):
            self.assertIn(token, self.library)

    def test_entrypoints_and_orchestrator_use_canonical_contract(self) -> None:
        agents = (SUITE_ROOT / ".agents" / "skills" / "dev-spec" / "SKILL.md").read_text(encoding="utf-8")
        claude = (SUITE_ROOT / ".claude" / "skills" / "dev-spec" / "SKILL.md").read_text(encoding="utf-8")
        for entry in (agents, claude, self.skill):
            description = next(line for line in entry.splitlines() if line.startswith("description:"))
            self.assertIn("外部快照", description)
            self.assertIn("业务流程", description)
        self.assertIn("../../../dev-spec/SKILL.md", agents)
        self.assertIn("${CLAUDE_SKILL_DIR}/../../../dev-spec/SKILL.md", claude)
        orchestrator = (SUITE_ROOT / "dev-orch" / "AGENT.md").read_text(encoding="utf-8")
        self.assertIn("同一候选、规则增量版本和条目范围", orchestrator)
        self.assertIn("当前有效 `Pass`", orchestrator)
        self.assertIn("发布映射", orchestrator)


if __name__ == "__main__":
    unittest.main()
