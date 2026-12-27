from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ROOT.parent


class DevDesignContractTests(unittest.TestCase):
    def test_detail_defines_implementation_inputs_without_claiming_execution(self) -> None:
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for token in ("DET", "DDEC", "DATA", "MIG", "API", "EVT", "JOB", "CFG", "DVAL"):
            self.assertIn(token, skill)
        self.assertIn("不得自行宣布验证通过", skill)
        self.assertIn("完整测试用例由 `dev-test` 设计", skill)
        self.assertIn("复杂度与拆分治理", skill)

    def test_scoped_design_and_evidence_reuse(self):
        for name, detail in (("dev-dsn","详细设计基线"),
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

    def test_fia_can_use_existing_sources_without_design(self) -> None:
        delivery = (ROOT / "references/delivery.md").read_text(encoding="utf-8")
        handoff = next((line for line in delivery.splitlines() if "dev-fia" in line), "")
        for term in ("前端或交互消费方", "可引用版本", "`API/EVT` 或机器契约", "存量契约或代码", "无需先做"):
            self.assertIn(term, handoff)

    def test_architecture_keeps_its_own_scope(self) -> None:
        skill = (ROOT / "references/architecture.md").read_text(encoding="utf-8")
        for token in ("DEC", "MOD", "FLOW", "VAL", "系统边界", "模块职责", "详细设计", "dev-test"):
            self.assertIn(token, skill)
        for boundary in ("字段级", "类级", "完整测试步骤", "自动化脚本"):
            self.assertIn(boundary, skill)
        self.assertIn("复杂度与拆分治理", skill)

    def test_design_depth_and_artifact_boundaries(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        routing = skill.split("## 详细设计", 1)[0]
        for term in ("直接详细设计", "局部决策随 G3", "G2 → G3", "只做概要设计",
                     "只做详细设计", "references/architecture.md", "不自行确认"):
            self.assertIn(term, routing)
        for term in ("技术设计说明书", "直接追踪到 `DET`", "不生成空章节"):
            self.assertIn(term, skill)
        guide = (ROOT / "references/architecture.md").read_text(encoding="utf-8")
        for term in ("架构驱动", "候选方案", "数据归属", "失败路径"):
            self.assertIn(term, guide)
        delivery = (ROOT / "references/architecture-delivery.md").read_text(encoding="utf-8")
        self.assertIn("概要设计基线", delivery)

    def test_design_depth_is_independent_of_packaging(self):
        checks = {
            "SKILL.md": ("直接 G3", "分册", "逐个", "技术设计说明书", "清单"),
            "references/architecture-delivery.md": ("按模块拆分", "验证目标", "变更日志"),
            "references/architecture-outline.md": ("端到端", "跨对象状态联动", "ER 图"),
            "references/implementation-unit.md": ("不变量", "伪代码", "原始输入", "提交点"),
            "references/delivery.md": ("历史编号", "逐个", "变更日志", "check_design.py"),
            "references/review-checklist.md": ("清单", "正文", "替代", "交接"),
        }
        for relative, terms in checks.items():
            text = (ROOT / relative).read_text(encoding="utf-8")
            for term in terms:
                with self.subTest(relative=relative, term=term):
                    self.assertIn(term, text)
        self.assertNotIn("默认一份", (ROOT / "SKILL.md").read_text(encoding="utf-8"))

    def test_one_entry_per_host(self):
        core = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        description = core.split('description: "', 1)[1].split('"', 1)[0]
        for host in (".agents", ".claude"):
            folder = SUITE_ROOT / host / "skills"
            adapter = (folder / "dev-dsn/SKILL.md").read_text(encoding="utf-8")
            self.assertIn("name: dev-dsn", adapter)
            self.assertIn(description, adapter)
            self.assertIn("../../../dev-dsn/SKILL.md", adapter)
            for old in ("dev-hld", "dev-lld"):
                self.assertFalse((folder / old / "SKILL.md").exists())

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
