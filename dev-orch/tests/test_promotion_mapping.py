from __future__ import annotations

import importlib.util
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch


SUITE_ROOT = Path(__file__).resolve().parents[2]
PROMOTION_TOOLS = {
    "mcp__dev_state__promotion_prepare",
    "mcp__dev_state__promotion_confirm",
}


def agent_tools(name: str) -> set[str]:
    document = (SUITE_ROOT / ".claude" / "agents" / f"{name}.md").read_text(encoding="utf-8")
    frontmatter = document.split("---", 2)[1]
    tools = re.search(r"^tools:\s*(.+)$", frontmatter, re.MULTILINE)
    if tools is None:
        raise AssertionError(f"{name} has no tools allowlist")
    return {tool.strip() for tool in tools.group(1).split(",")}


class PromotionMappingTests(unittest.TestCase):
    def test_suite_rejects_missing_plugin_names_and_cross_role_mutations(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "promotion_suite_validator", SUITE_ROOT / "dev-orch/scripts/validate_suite.py",
        )
        suite = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(suite)
        original_read = Path.read_text
        for agent in ("dev-orch", "dev-specialist"):
            target = SUITE_ROOT / ".claude/agents" / f"{agent}.md"
            for mutation in ("missing-plugin", "cross-role"):
                def changed_tools(path: Path, *args, **kwargs):
                    text = original_read(path, *args, **kwargs)
                    if path != target:
                        return text
                    if mutation == "missing-plugin":
                        return re.sub(r", mcp__plugin_dev-skills_dev_state__[A-Za-z_]+", "", text)
                    forbidden = "artifact_put" if agent == "dev-orch" else "change_put"
                    return text.replace("tools: ", f"tools: mcp__plugin_dev-skills_dev_state__{forbidden}, ", 1)

                with self.subTest(agent=agent, mutation=mutation), patch.object(Path, "read_text", changed_tools):
                    errors = suite.validate_suite(SUITE_ROOT)
                self.assertTrue(any(f"{agent} agent tool allowlist is invalid" in error for error in errors), errors)

    def test_plugin_agents_can_resolve_the_registered_server_tool_names(self) -> None:
        plugin = json.loads((SUITE_ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertIn("dev_state", plugin["mcpServers"])
        server_name = re.sub(r"[^A-Za-z0-9_-]", "_", f"plugin_{plugin['name']}_dev_state")
        for agent in ("dev-orch", "dev-specialist"):
            with self.subTest(agent=agent):
                tools = agent_tools(agent)
                project_tools = {name for name in tools if name.startswith("mcp__dev_state__")}
                self.assertTrue(project_tools)
                for name in project_tools:
                    operation = name.removeprefix("mcp__dev_state__")
                    self.assertIn(f"mcp__{server_name}__{operation}", tools)

    def test_plugin_names_do_not_broaden_role_permissions(self) -> None:
        prefix = "mcp__plugin_dev-skills_dev_state__"
        orchestrator = agent_tools("dev-orch")
        specialist = agent_tools("dev-specialist")
        self.assertIn(prefix + "artifact_put", specialist)
        self.assertNotIn(prefix + "artifact_put", orchestrator)
        for name in ("promotion_prepare", "promotion_confirm"):
            self.assertIn(prefix + name, specialist)
            self.assertNotIn(prefix + name, orchestrator)
        for name in ("change_put", "lifecycle_put", "handoff_accept", "work_complete", "invalidation_apply"):
            self.assertIn(prefix + name, orchestrator)
            self.assertNotIn(prefix + name, specialist)
        self.assertFalse({name for name in orchestrator | specialist if "*" in name})

    def test_specialist_can_prepare_and_confirm_own_promotion(self) -> None:
        self.assertTrue(PROMOTION_TOOLS <= agent_tools("dev-specialist"))

    def test_promotion_does_not_grant_specialist_orchestration_writes(self) -> None:
        tools = agent_tools("dev-specialist")
        forbidden_prefixes = (
            "mcp__dev_state__change_", "mcp__dev_state__lifecycle_",
            "mcp__dev_state__handoff_", "mcp__dev_state__work_",
            "mcp__dev_state__agent_run_", "mcp__dev_state__invalidation_",
        )
        self.assertFalse({tool for tool in tools if tool.startswith(forbidden_prefixes)})

    def test_orchestrator_has_no_promotion_or_project_write_capability(self) -> None:
        tools = agent_tools("dev-orch")
        self.assertFalse(PROMOTION_TOOLS & tools)
        self.assertFalse({"Write", "Edit", "Bash", "NotebookEdit", "mcp__dev_state__artifact_put"} & tools)

    def test_claude_mapping_identifies_optional_promotion_owner_and_authorization(self) -> None:
        document = (SUITE_ROOT / "dev-orch" / "references" / "platform-mapping.md").read_text(encoding="utf-8")
        claude = document.split("## Claude Code", 1)[1].split("## 无子代理宿主", 1)[0]
        for requirement in (
            "dev-specialist", "promotion_prepare", "promotion_confirm",
            "[外置状态契约](external-state-contract.md#promotion)",
            "可选", "最终产物", "已有用户或项目授权", "不授予写入权限",
            "实际路径", "内容哈希", "证据", "不要求所有文件写入",
        ):
            with self.subTest(requirement=requirement):
                self.assertIn(requirement, claude)


if __name__ == "__main__":
    unittest.main()
