---
name: dev-spec
description: 建立、查询和维护项目业务规格库，按端到端流程、业务能力、对象和场景区分已确认规格与已核实现状。支持存量建库、现状刷新、影响分析、版本追溯及已确认需求的增量预览和合入。业务语义确认交给 dev-req。
disable-model-invocation: false
---

# Claude Code Adapter

Before acting, read `${CLAUDE_SKILL_DIR}/../../../dev-spec/SKILL.md` completely and follow it as the canonical workflow.
Treat `${CLAUDE_SKILL_DIR}/../../../dev-spec` as the Skill root and resolve every relative reference from there.
This adapter changes discovery and invocation policy only; do not add, remove, or reinterpret core workflow rules.
