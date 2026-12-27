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

    def test_shared_skill_scope(self):
        self.check_terms("README.md", "dev-orch/references/document-header.md#技能通用性原则")
        self.check_terms("dev-orch/references/document-header.md",
                         "## 技能通用性原则", "当前项目", "测试项目", "不得作为")
        self.check_terms("dev-req/SKILL.md", "document-header.md#技能通用性原则")

    def test_shared_document_guidance(self):
        for skill in ("req", "hld", "lld", "test"):
            self.check_terms(f"dev-{skill}/references/outline.md",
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

if __name__ == "__main__":
    unittest.main()
