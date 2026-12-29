---
name: dev-ctx
description: 按业务场景梳理现有功能，结合业务规则和实现证据解释处理条件、结果与例外。支持业务导览、技术路径追踪、局部问答和可复用上下文。
disable-model-invocation: true
---

# Claude Code Adapter

Before acting, read `${CLAUDE_SKILL_DIR}/../../../dev-ctx/SKILL.md` completely and follow it as the canonical workflow.
Treat `${CLAUDE_SKILL_DIR}/../../../dev-ctx` as the Skill root and resolve every relative reference from there.
This adapter changes discovery and invocation policy only; do not add, remove, or reinterpret core workflow rules.
