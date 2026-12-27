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

    def test_full_architecture_stands_alone_before_detail(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8").split("## 详细设计", 1)[0]
        self.assertIn("独立评审", skill)
        guide = (ROOT / "references/architecture.md").read_text(encoding="utf-8")
        delivery = (ROOT / "references/architecture-delivery.md").read_text(encoding="utf-8")
        review = (ROOT / "references/architecture-review-checklist.md").read_text(encoding="utf-8")
        for term in ("历史概要", "完整设计", "增量", "独立评审"):
            self.assertIn(term, guide)
        for term in ("check_design.py", "diagram", "触发条件", "历史概要"):
            self.assertIn(term, delivery)
        for term in ("端到端", "跨对象状态联动", "撤销", "聚合", "仅凭概要"):
            self.assertIn(term, review)

    def test_architecture_is_reviewable_by_feature_before_detail(self):
        for path, terms in {
            "SKILL.md": ("开发者", "逐功能", "程序对象"),
            "references/architecture.md": ("逐项", "复用说明", "标准设计", "深度设计", "跨系统", "只读"),
            "references/architecture-outline.md": (
                "功能开发清单", "功能实现方案", "核心程序对象", "总体技术架构图",
                "模块依赖图", "只读", "开发顺序", "完成条件"),
            "references/architecture-delivery.md": ("逐功能", "开发顺序", "反向"),
            "references/architecture-review-checklist.md": (
                "程序对象", "逐功能", "只读", "业务结果", "开发依赖"),
        }.items():
            body = (ROOT / path).read_text(encoding="utf-8")
            for term in terms:
                with self.subTest(path=path, term=term):
                    self.assertIn(term, body, f"{path} 缺少 {term}")
            for stale in ("没有输出字段、索引、完整接口参数、类、函数、算法或代码",
                          "只回答“系统如何拆分"):
                self.assertNotIn(stale, body)

    def test_overview_depth_tracks_risk_and_allows_non_service_projects(self):
        refs = ROOT / "references"
        guide = (refs / "architecture.md").read_text(encoding="utf-8")
        depth = guide.split("### 按设计项选择深度", 1)[1].split("## 按需读取", 1)[0]
        self.assertRegex(depth, r"大系统.*只读筛选.*可直接 G3")
        self.assertRegex(depth, r"小工具.*部分成功.*先做 G2")
        self.assertIn("无服务端的本地工具", depth)
        self.assertIn("本地提交、对方受理和最终完成", depth)
        outline = (refs / "architecture-outline.md").read_text(encoding="utf-8")
        for term in ("目录可以合并、重排", "纯技术需求", "没有持久化时", "不存在外部依赖时"):
            self.assertIn(term, outline)
        delivery = (refs / "architecture-delivery.md").read_text(encoding="utf-8")
        self.assertRegex(delivery, r"逐功能方案缺失.*保持草案")

    def test_overview_reference_links_match_reordered_sections(self):
        outline = (ROOT / "references/architecture-outline.md").read_text(encoding="utf-8")
        links = re.findall(r"^([0-9]+)\. \[(.+?)\]\(#(.+?)\)$", outline, re.M)
        headings = re.findall(r"^## ([0-9]+)\. (.+)$", outline, re.M)
        self.assertTrue(headings)
        self.assertEqual(links, [(number, title, f"{number}-{title}") for number, title in headings])
        self.assertEqual([int(number) for number, _ in headings], list(range(1, len(headings) + 1)))

    def test_full_detail_keeps_implementation_depth(self):
        for path, terms in {
            "SKILL.md": ("完整重编", "字段", "实现反馈"),
            "references/delivery.md": ("完整重编", "增量", "历史详设", "rows"),
            "references/outline.md": ("状态转换图", "主流程图", "错误码", "实施顺序"),
            "references/implementation-unit.md": ("历史实现反馈", "边界输入", "提交后"),
            "references/review-checklist.md": ("脱离旧稿", "索引", "字段类型", "接口权限"),
        }.items():
            body = (ROOT / path).read_text(encoding="utf-8")
            for term in terms:
                with self.subTest(path=path, term=term):
                    self.assertIn(term, body)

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
