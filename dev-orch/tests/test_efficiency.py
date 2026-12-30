"""Offline regression checks. Exact token estimates use scripts/measure_context.mjs."""
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


class EfficiencyTests(unittest.TestCase):
    def test_exploration_stops_before_specialist_work(self):
        core = read("dev-orch/AGENT.md")
        self.assertRegex(core, r"(?<!\d)5\s*轮")
        self.assertRegex(core, r"(?<!\d)10\s*次")
        for role in ("dev-fix", "dev-ctx", "dev-impl"):
            self.assertIn(role, core)

    def test_claude_reserves_reporting_turns(self):
        adapter = read(".claude/agents/dev-orch.md")
        self.assertIn("maxTurns: 60", adapter)
        self.assertRegex(adapter, r"(?<!\d)5\s*轮")
        self.assertIn("dev-specialist", adapter)

    def test_startup_is_bounded_and_routes_all_skills(self):
        agent = read("dev-orch/AGENT.md")
        routing = read("dev-orch/references/capability-routing.md")
        launch = read(".agents/skills/dev-orch/SKILL.md")
        self.assertLessEqual(len(launch + agent + routing), 3700)
        for skill in ROOT.glob("dev-*/SKILL.md"):
            self.assertIn(skill.parent.name, routing)
        for marker in ("direct", "route-only", "session-coordinate", "durable-coordinate", "CompensatingControls"):
            self.assertIn(marker, agent)

    def test_fork_does_not_relaunch_orchestrator(self):
        command = read(".claude/skills/dev-orch/SKILL.md")
        self.assertIn("agent: dev-orch", command)
        self.assertIn("context: fork", command)
        self.assertIn("../../../dev-orch/AGENT.md", command)

    def test_entry_budget(self):
        paths = list(ROOT.glob("dev-*/SKILL.md")) + [ROOT / "dev-orch/AGENT.md"]
        self.assertEqual(len(paths), 11)
        self.assertLessEqual(sum(len(read(p)) for p in paths), 40500)

    def test_handoff_and_reuse_limits(self):
        handoff = read("dev-orch/references/handoff-contract.md")
        impact = read("dev-orch/references/rule-impact.md")
        for term in ("dev-val", "dev-cr", "dev-impl", "Prepared", "Accepted"):
            self.assertIn(term, handoff)
        for term in ("candidate", "scope", "assessments", "rule_increment_ref", "entry_scope"):
            self.assertIn(term, impact)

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
