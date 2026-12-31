---
name: dev-ctx
description: 按业务场景理解项目，独立核实入口、实现路径、数据变化和影响，发现业务知识缺口。支持局部问答、增量复核和 .context/ 项目技术指南维护。
disable-model-invocation: true
---

# Claude Code Adapter

Before acting, read `${CLAUDE_SKILL_DIR}/../../../dev-ctx/SKILL.md` completely and follow it as the canonical workflow.
Treat `${CLAUDE_SKILL_DIR}/../../../dev-ctx` as the Skill root and resolve every relative reference from there.
This adapter changes discovery and invocation policy only; do not add, remove, or reinterpret core workflow rules.
