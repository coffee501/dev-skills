from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent


class DevHldContractTests(unittest.TestCase):
    def test_core_workflow_precedes_delivery_rules(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text("utf8")
        workflow = skill.split("# Dev ", 1)[1].split("../dev-orch/", 1)[0]
        for term in ('架构驱动', '候选方案', '数据归属', '失败路径'):
            self.assertIn(term, workflow)

    def test_scoped_design_and_evidence_reuse(self):
        for name, detail in (("dev-hld","概要设计基线"), ("dev-lld","详细设计基线"),
                             ("dev-test","AUT Ready"), ("dev-fia","ConditionallyReady"),
                             ("dev-biz",None)):
            with self.subTest(name=name):
                root = SUITE_ROOT / name
                skill = (root / "SKILL.md").read_text(encoding="utf-8")
                self.assertIn("仅补", skill)
                self.assertIn("版本", skill)
                if detail:
                    self.assertIn("references/delivery.md", skill)
                    self.assertIn(detail, (root / "references/delivery.md").read_text(encoding="utf-8"))
                    self.assertLess(len(skill), 2800)

    def test_hld_owns_architecture_without_absorbing_detail_or_execution(self) -> None:
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for token in ("DEC", "MOD", "FLOW", "VAL", "系统边界", "模块职责", "dev-lld", "dev-test"):
            self.assertIn(token, skill)
        for boundary in ("字段级", "类级", "完整测试步骤", "自动化脚本"):
            self.assertIn(boundary, skill)
        self.assertIn("复杂度与拆分治理", skill)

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
