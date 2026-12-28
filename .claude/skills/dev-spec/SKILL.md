---
name: dev-spec
description: 按业务能力和场景维护项目业务约束库，依据 Git 提交或外部快照查询指定版本的业务约束及关联业务流程、预览或合入已确认的需求增量，并追溯规则历史。业务语义确认交给 dev-req。
disable-model-invocation: false
---

# Claude Code Adapter

Before acting, read `${CLAUDE_SKILL_DIR}/../../../dev-spec/SKILL.md` completely and follow it as the canonical workflow.
Treat `${CLAUDE_SKILL_DIR}/../../../dev-spec` as the Skill root and resolve every relative reference from there.
This adapter changes discovery and invocation policy only; do not add, remove, or reinterpret core workflow rules.
