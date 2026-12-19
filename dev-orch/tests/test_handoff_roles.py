from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


class HandoffRolesTest(unittest.TestCase):
    def test_handoff_ownership_across_hosts(self):
        requirements = {
            "dev-orch/references/handoff-contract.md": (
                "来源 Skill 起草", "dev-orch` 登记", "目标责任方", "临时编号", "未登记",
            ),
            "dev-orch/references/platform-mapping.md": ("handoff-contract.md", "未登记"),
            ".claude/agents/dev-specialist.md": ("Prepared HOF", "不创建或推进 CHG/HOF/LCV/WIT"),
            ".claude/agents/dev-orch.md": ("登记", "Prepared HOF", "目标责任方的明确决定"),
            "dev-orch/references/output-contracts.md": ("来源只起草", "核对并登记"),
            "dev-ctx/SKILL.md": ("起草 `Prepared HOF`",),
            "dev-cr/SKILL.md": ("起草 `Prepared HOF`",),
            "README.md": ("起草", "Prepared HOF", "dev-orch` 登记"),
        }
        for path, markers in requirements.items():
            with self.subTest(path=path):
                content = (ROOT / path).read_text(encoding="utf-8")
                for marker in markers:
                    self.assertTrue(marker in content, f"{path} missing {marker}")


if __name__ == "__main__":
    unittest.main()
