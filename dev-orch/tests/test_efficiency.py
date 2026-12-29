"""Offline regression checks. Exact token estimates use scripts/measure_context.mjs."""
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


class EfficiencyTests(unittest.TestCase):
    def test_exploration_stops_before_specialist_work(self):
        core = read("dev-orch/AGENT.md")
        for rule in ("累计最多5轮", "10次业务代码工具调用", "先到即停",
                     "证据够就立即分派", "原因未明的故障交 dev-fix",
                     "需跨模块核实实现事实交 dev-ctx", "实施直接交 dev-impl", "不重置预算"):
            self.assertIn(rule, core)
        self.assertNotIn("独立性需要时才分派", core)

    def test_claude_reserves_reporting_turns(self):
        adapter = read(".claude/agents/dev-orch.md")
        self.assertIn("maxTurns: 60", adapter)
        self.assertIn("剩余5轮", adapter)
        self.assertIn("不得递归调用", adapter)
        self.assertIn("dev-specialist", adapter)

    def test_startup_is_bounded_and_routes_all_skills(self):
        agent = read("dev-orch/AGENT.md")
        routing = read("dev-orch/references/capability-routing.md")
        launch = read(".agents/skills/dev-orch/SKILL.md")
        self.assertLessEqual(len(launch + agent + routing), 3700)
        for skill in ROOT.glob("dev-*/SKILL.md"):
            self.assertIn(skill.parent.name, routing)
        for marker in ("不建正式任务图", "不重复分派", "不提升", "独立批准", "不得"):
            self.assertIn(marker, agent)

    def test_fork_does_not_relaunch_orchestrator(self):
        command = read(".claude/skills/dev-orch/SKILL.md")
        self.assertIn("agent: dev-orch", command)
        self.assertIn("do not launch another orchestrator", command)
        self.assertIn("already loaded", command)

    def test_entry_budget(self):
        paths = list(ROOT.glob("dev-*/SKILL.md")) + [ROOT / "dev-orch/AGENT.md"]
        self.assertEqual(len(paths), 11)
        self.assertLessEqual(sum(len(read(p)) for p in paths), 40500)

    def test_handoff_and_reuse_limits(self):
        handoff = read("dev-orch/references/handoff-contract.md")
        impact = read("dev-orch/references/rule-impact.md")
        for term in ("同一候选", "验证交接", "dev-cr", "dev-impl", "不重复登记"):
            self.assertIn(term, handoff)
        for term in ("候选", "基准", "失效", "不重复分派", "运行前", "独立"):
            self.assertIn(term, impact)

    def test_read_only_and_recalculation_do_not_expand_scope(self):
        self.assertIn("局部只读查询不自动调用", read("dev-orch/references/rule-reconciliation.md"))
        for path in ("dev-val/SKILL.md", "dev-orch/references/rule-impact.md"):
            with self.subTest(path=path):
                self.assertIn("仅重算门禁不触发合入", read(path))

    def test_direct_queries_do_not_require_a_lifecycle_route(self):
        cases = json.loads(read("dev-orch/tests/orchestration-cases.json"))["cases"]
        by_id = {case["id"]: case for case in cases}
        for case_id in ("business-understanding-direct", "feature-context-direct",
                        "business-question-direct", "rule-specification-direct"):
            case = by_id[case_id]
            self.assertEqual(case["mode"], "direct")
            self.assertIsNone(case["lifecycle_route_ref"])
            self.assertEqual(len(case["route"]), 1)

    def test_professional_details_remain_reachable(self):
        for skill, ref in (("impl", "design-probe"), ("val", "validation-workflow"),
                           ("spec", "merge-workflow"), ("test", "delivery"),
                           ("dsn", "architecture-delivery"), ("dsn", "delivery"), ("fia", "delivery")):
            with self.subTest(skill=skill):
                path = f"references/{ref}.md"
                self.assertIn(f"({path})", read(f"dev-{skill}/SKILL.md"))
                self.assertTrue(read(f"dev-{skill}/{path}").strip())


if __name__ == "__main__":
    unittest.main()
