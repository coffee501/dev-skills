# Repository Guidelines

> **文档产物设计原则**
>
> 本原则仅适用于供 AI 与开发者在编码前核对需求理解和实现方向的文档产物，如需求文档、概要设计、详细设计和测试设计。双方应能据此判断 AI 的理解和方案是否正确、完整、合理，是否符合开发者的预期，并及时纠偏。
>
> 开发、修改和评审套件时，按用途判断适用范围，混合文档只检查承担上述用途的部分。若内容要求、模板、格式、去重、篇幅、追踪或校验机制妨碍双方理解和纠偏，就调整相关规则。实现、评审和验证报告按各自职责评估。详见[文档产物设计原则](dev-orch/references/document-header.md#文档产物设计原则)。

## 套件通用原则

> **清晰优先于去重，业务完整性优先于篇幅精简。**
>
> **所有技能都必须保持通用性，作为开发套件的一部分，适用于不同业务领域、技术栈和规模的项目。**
> 项目特有的业务规则、目录结构和工具配置应从目标项目或用户输入中获取，禁止将单个项目的约定写成技能的默认要求。

## 仓库结构

本仓库维护面向 Codex 和 Claude Code 的开发技能。修改前先确定规则的归属。

- `dev-orch/AGENT.md` 定义任务调度流程，跨技能共用的产物和交接协议放在 `dev-orch/references/`。
- 各专业技能在 `dev-*/SKILL.md` 中定义工作流程。`references/` 存放模板和细则，`tests/` 存放测试与用例。
- `dev-state/server/` 实现状态服务。`docs/workflow.md` 介绍整体流程。
- `.agents/skills/` 和 `.claude/skills/` 分别提供两个平台的启动入口。流程变更应修改对应的核心文件，避免在入口重复维护规则。

## 本地开发与验证

在仓库根目录运行以下命令。建议使用与 CI 一致的 Python 3.12 和 Node.js 22.5，并安装 PowerShell。

| 命令 | 用途 |
| --- | --- |
| `python dev-orch/scripts/validate_suite.py` | 检查技能结构和共享协议 |
| `python -m unittest discover -s dev-req/tests -p "test_*.py" -v` | 单独验证需求技能，可替换测试目录 |
| `node --test dev-state/tests/state-store.test.mjs` | 验证状态存储行为 |
| `python scripts/validate_all.py` | 运行全量检查，覆盖 Python、PowerShell 和 Node.js |

## 编码与命名

技能目录使用 `dev-` 前缀和小写短横线命名。Markdown 使用中文说明，保留协议字段、命令和文件名的原始拼写。Python 使用 4 个空格缩进，函数名采用 `snake_case`。Node.js 使用 ES 模块、2 个空格缩进和 `camelCase` 函数名。

## 测试要求

Python 测试使用 `unittest`，文件名为 `test_*.py`。Node.js 使用内置测试运行器，文件名为 `*.test.mjs`。修改技能行为时，在对应模块补充正常路径和边界用例。例如，修改调度规则时，同时验证应触发和不应触发的请求。新增带 Python 测试的技能时，将其加入 `scripts/validate_all.py` 的 `TEST_MODULES`。

## 提交与拉取请求

沿用 `类型(范围): 摘要` 格式，例如 `feat(dev-req): 补充验收条件追踪规则`。跨模块变更可使用 `suite` 作为范围。

提交拉取请求前运行全量检查。说明变更目的、受影响的技能和验证结果，有关联议题时附上链接。若交付文档格式发生变化，提供修改前后的示例片段。
