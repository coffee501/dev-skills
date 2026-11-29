---
name: dev-cr
description: "独立审查后端与集成的实际实现及变更，判断其是否正确、完整地落实有效需求与设计，并识别实现质量与工程风险；输出可追踪的发现、评审结论和整改建议。"
disable-model-invocation: false
---

# Claude Code Adapter

Before acting, read `${CLAUDE_SKILL_DIR}/../../../dev-cr/SKILL.md` completely and follow it as the canonical workflow.
Treat `${CLAUDE_SKILL_DIR}/../../../dev-cr` as the Skill root and resolve every relative reference from there.
This adapter changes discovery and invocation policy only; do not add, remove, or reinterpret core workflow rules.
