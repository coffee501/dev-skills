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
        for skill in ("req", "dsn"):
            self.check_terms(f"dev-{skill}/SKILL.md", "继承", "去重", "人工裁决",
                             "证据缺口", "逐笔审批", "默认结果", "解除条件")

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

    def test_shared_document_guidance(self):
        for skill in ("req", "dsn", "test"):
            self.check_terms(f"dev-{skill}/references/outline.md",
                             "../../dev-orch/references/document-header.md")
        self.check_terms("dev-dsn/references/architecture-outline.md",
                         "../../dev-orch/references/document-header.md")
        self.check_terms("README.md", "dev-orch/references/document-header.md#文档写作核心原则")
        self.check_terms("dev-orch/references/document-header.md",
                         "## 文档写作核心原则", "清晰优先于去重，业务完整性优先于篇幅精简",
                         "允许必要的重复", "保持口径一致",
                         "沿用原编号", "REQ-Q-", "HLD-Q-", "LLD-Q-", "TEST-Q-",
                         "证据缺口", "人工决策", "未确认")

    def test_requirement_trace(self):
        contract = self.check_terms("dev-req/references/output-contracts.md",
                                    "每条核心规则至少关联一条验收标准", "未解决 P0", "outline.md")
        self.assertNotIn("默认隐藏", contract)
        self.check_terms("dev-req/references/outline.md", "CHG", "权限", "异常", "验收标准", "待确认")

    def test_method_design(self):
        self.check_terms("dev-dsn/SKILL.md", "implementation-unit.md", "调用链", "读写", "回滚")
        unit = self.check_terms("dev-dsn/references/implementation-unit.md",
                                "逻辑签名", "执行顺序", "失败结果", "通过编号引用")
        self.assertIn("默认以伪代码表达执行控制", unit)
        self.assertIn("等效表达", unit)
        self.check_terms("dev-dsn/references/outline.md", "核心方法", "读写条件", "失败结果", "验证点")

    def test_change_report(self):
        self.check_terms("dev-spec/SKILL.md", "references/change-report.md")
        self.check_terms("dev-spec/references/change-report.md", "原规则", "新规则",
                         "验收场景", "仅预览", "已合入", "归档", "已废止")


if __name__ == "__main__":
    unittest.main()
