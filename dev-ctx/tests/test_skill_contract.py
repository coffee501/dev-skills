from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent


class DevCtxContractTests(unittest.TestCase):
    def test_routine_execution_and_reuse(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
        for term in ['复用有效证据', '定向解释直接']:
            self.assertIn(term, skill)

    def test_existing_rule_discovery_and_handoffs(self) -> None:
        obligations = {
            "dev-biz": ("未登记", "只读"),
            "dev-ctx": ("规则到行为", "行为到规则", "未覆盖"),
            "dev-req": ("存量补录", "废止", "替代规则"),
            "dev-impl": ("Unchanged", "历史偏差"),
            "dev-cr": ("双向", "废止", "历史偏差"),
            "dev-fia": ("用户可见", "dev-req"),
        }
        for skill, terms in obligations.items():
            with self.subTest(skill=skill):
                text = (SUITE_ROOT / skill / "SKILL.md").read_text(encoding="utf-8")
                paragraph = next((line for line in text.splitlines() if "rule-reconciliation.md" in line), "")
                for term in terms:
                    self.assertIn(term, paragraph)

    def test_module_views_reuse_facts_and_track_dependent_consumers(self) -> None:
        views = (ROOT / "references/consumer-views.md").read_text("utf8")
        self.assertRegex(views, r"按模块.*提供方.*消费方.*契约.*版本.*证据")
        self.assertRegex(views, r"增量.*复用.*CTXF/CTXP.*原号.*CTXG.*依赖")
        self.assertRegex(views, r"概要设计.*详细设计.*不能替代.*实现证据")

    def test_fia_view_distinguishes_existing_behavior_from_contract_authority(self) -> None:
        views = (ROOT / "references/consumer-views.md").read_text(encoding="utf-8")
        row = next((line for line in views.splitlines() if "| `dev-fia`" in line), "")
        self.assertRegex(row, r"存量契约或代码.*版本.*证据.*\|.*目标契约")

    def test_context_artifact_family_and_eligibility_are_defined(self) -> None:
        package = (ROOT / "references" / "context-package.md").read_text(encoding="utf-8")
        artifacts = (ROOT / "references" / "context-artifacts.md").read_text(encoding="utf-8")
        self.assertIn("Eligible CTX", package)
        for token in (
            "type: implementation-context", "type: implementation-context-fact",
            "type: implementation-context-path", "type: implementation-context-gap",
        ):
            self.assertIn(token, package + artifacts)
        self.assertIn("blocking_for", artifacts)
        self.assertIn("freshness", artifacts)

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
