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

    def test_reader_structure(self):
        doc = (ROOT / "references/outline.md").read_text("utf8")
        headings = re.findall(r"^## [0-9]+[.] (.+)$", doc, re.M)
        self.assertEqual(headings, "需求概述 业务概览 功能清单 功能需求 公共业务规则 非功能需求 集成与兼容要求 需求影响与风险".split())
        unit = doc.split("## 4. 功能需求")[1].split("## 5.")[0]
        for term in ("前置条件", "业务规则", "异常", "权限", "验收标准", "公共业务规则"):
            self.assertIn(term, unit)
        for term in ("不重复", "跨功能验收", "双向", "未解决的 P0"):
            self.assertIn(term, doc)

    def test_routine_execution_and_reuse(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
        for term in ['只更新受影响', '复用有效证据', 'Given / When / Then']:
            self.assertIn(term, skill)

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
