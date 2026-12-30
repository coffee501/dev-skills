from __future__ import annotations

import re
import json
import unittest
from pathlib import Path


ORCH_ROOT = Path(__file__).resolve().parents[1]
SUITE_ROOT = ORCH_ROOT.parent


class DevOrchContractTests(unittest.TestCase):
    def test_orchestrator_core_has_thin_launchers(self) -> None:
        self.assertTrue((ORCH_ROOT / "AGENT.md").is_file())
        self.assertTrue((SUITE_ROOT / ".codex" / "agents" / "dev-orch.toml").is_file())
        self.assertFalse((ORCH_ROOT / "SKILL.md").exists())
        self.assertFalse((ORCH_ROOT / "agents" / "openai.yaml").exists())
        launcher = (SUITE_ROOT / ".agents" / "skills" / "dev-orch" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("AGENT.md", launcher)
        self.assertLess(len(launcher.splitlines()), 20)
        plugin = json.loads((SUITE_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertIn("./.claude/skills/dev-orch", plugin["skills"])
        self.assertIn("./.claude/agents/dev-orch.md", plugin["agents"])

    def test_readme_has_one_orchestrator_entry_and_canonical_rule_links(self) -> None:
        readme = (SUITE_ROOT / "README.md").read_text(encoding="utf-8")
        for relative in (
            "dev-orch/AGENT.md",
            "dev-orch/references/capability-routing.md",
            "dev-orch/references/orchestration-interface.md",
            "dev-orch/references/lifecycle-state-model.md",
            "dev-orch/references/handoff-contract.md",
            "dev-orch/references/invalidation-rules.md",
            "dev-orch/references/artifact-contract.md",
            "dev-orch/references/platform-mapping.md",
            "dev-orch/references/external-state-contract.md",
            "dev-orch/references/orchestration-protocol.md",
        ):
            self.assertTrue((SUITE_ROOT / relative).is_file(), relative)
            self.assertIn(f"]({relative})", readme)

    def test_forward_evaluation_has_replayable_single_stage_trial(self) -> None:
        catalog = json.loads((ORCH_ROOT / "tests/orchestration-cases.json").read_text(encoding="utf-8"))
        trial = next(case for case in catalog["cases"] if case["id"] == "single-stage-direct-route")
        self.assertTrue(trial["request"].strip())
        self.assertEqual(trial["mode"], "direct")
        self.assertEqual(trial["route"], ["dev-test"])
        self.assertIsNone(trial["lifecycle_route_ref"])
        self.assertTrue(trial["invariants"])

    def test_claude_specialist_has_separate_artifact_write_capability(self) -> None:
        plugin = json.loads((SUITE_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertIn("./.claude/agents/dev-specialist.md", plugin["agents"])
        specialist = (SUITE_ROOT / ".claude" / "agents" / "dev-specialist.md").read_text(encoding="utf-8")
        orchestrator = (SUITE_ROOT / ".claude" / "agents" / "dev-orch.md").read_text(encoding="utf-8")
        self.assertIn("mcp__dev_state__artifact_put", specialist)
        self.assertIn("Write", specialist)
        self.assertNotIn("mcp__dev_state__artifact_put", orchestrator)

    def test_orchestrator_owns_lifecycle_after_lc_removal(self) -> None:
        skill = (ORCH_ROOT / "AGENT.md").read_text(encoding="utf-8")
        self.assertFalse((SUITE_ROOT / "dev-lc").exists())
        self.assertFalse((SUITE_ROOT / ".claude" / "skills" / "dev-lc").exists())
        for name in ("artifact-contract.md", "lifecycle-state-model.md", "handoff-contract.md", "invalidation-rules.md"):
            self.assertTrue((ORCH_ROOT / "references" / name).is_file())
            self.assertIn(name, skill)

    def test_agent_core_actively_routes_and_preserves_boundaries(self) -> None:
        skill = (ORCH_ROOT / "AGENT.md").read_text(encoding="utf-8")
        self.assertIn("$dev-orch", skill)
        for target in ("capability-routing.md", "outline.md", "orchestration-interface.md"):
            self.assertIn(target, skill)
        self.assertIn("session-coordinate", skill)
        self.assertIn("durable-coordinate", skill)
        self.assertIn("SWI-001", skill)
        self.assertIn("lifecycle_route_status: missing", skill)
        self.assertIn("lifecycle_route_ref", skill)
        self.assertIn("route_change_request", skill)
        self.assertIn("coordination_status: Completed", skill)
        for token in ("dev-cr", "IMP", "CompensatingControls", "state_persistence: none"):
            self.assertIn(token, skill)

    def test_route_and_execution_projection_are_distinct(self) -> None:
        interface = (ORCH_ROOT / "references" / "orchestration-interface.md").read_text(encoding="utf-8")
        for token in ("lifecycle_route_ref", "route_change_request", "coordination_status: Completed", "node_id"):
            self.assertIn(token, interface)

    def test_codex_manifest_requires_explicit_invocation(self) -> None:
        skills = SUITE_ROOT / ".agents" / "skills"
        self.assertIn("$dev-orch", (skills / "dev-orch/agents/openai.yaml").read_text(encoding="utf-8"))
        for name in ("dev-orch", "dev-ctx"):
            with self.subTest(skill=name):
                manifest = (skills / name / "agents/openai.yaml").read_text(encoding="utf-8")
                self.assertIn("allow_implicit_invocation: false", manifest)
        launcher = (skills / "dev-ctx/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("../../../dev-ctx/SKILL.md", launcher)

    def test_platform_mapping_covers_codex_native_agents(self) -> None:
        mapping = (ORCH_ROOT / "references" / "platform-mapping.md").read_text(encoding="utf-8")
        for token in (
            "spawn_agent", "followup_task", "send_message", "list_agents",
            "interrupt_agent", "wait_agent", "session-coordinate", "route-only",
            "SWI-001",
        ):
            self.assertIn(token, mapping)
        self.assertIn("REV Approved", mapping)

    def test_claude_adapters_reference_canonical_core(self) -> None:
        command = (SUITE_ROOT / ".claude" / "skills" / "dev-orch" / "SKILL.md").read_text(encoding="utf-8")
        agent = (SUITE_ROOT / ".claude" / "agents" / "dev-orch.md").read_text(encoding="utf-8")
        self.assertIn("../../../dev-orch/AGENT.md", command)
        self.assertIn("../../dev-orch/AGENT.md", agent)
        tools = re.search(r"(?m)^tools:\s*(.+)$", agent)
        self.assertIsNotNone(tools)
        allowed = {item.strip() for item in tools.group(1).split(",")}
        self.assertNotIn("mcp__dev_state__*", allowed)
        self.assertIn("mcp__dev_state__change_get", allowed)
        self.assertIn("mcp__dev_state__lifecycle_get", allowed)
        self.assertIn("mcp__dev_state__handoff_list", allowed)
        self.assertIn("mcp__dev_state__work_prepare", allowed)
        self.assertIn("mcp__dev_state__work_list", allowed)
        self.assertIn("mcp__dev_state__agent_run_list", allowed)
        for required in ("change_get_or_create", "change_put", "lifecycle_put", "handoff_prepare", "invalidation_apply", "work_complete", "work_cancel"):
            self.assertIn(f"mcp__dev_state__{required}", allowed)
        for forbidden in ("artifact_put", "promotion_prepare", "promotion_confirm"):
            self.assertNotIn(f"mcp__dev_state__{forbidden}", allowed)


if __name__ == "__main__":
    unittest.main()
