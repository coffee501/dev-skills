from __future__ import annotations

import re
import unittest
from pathlib import Path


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
