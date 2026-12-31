# Dev Skills

面向跨业务领域后端服务与系统集成开发阶段的套件。`dev-orch` 智能体理解目标、选择并主动调用专业 Skill，管理阶段路线、进度和交接；专业 Skill 也可独立使用。套件止于验证门，不执行发布、生产迁移、流量操作或生产运维。

当前插件版本由根目录 `VERSION` 定义，当前值为 `10.9.0`。正式产物协议最高版本为 `DEV-SUITE-8.1`。

## 架构与规则入口

整体流程、各 Skill 的输入与交接，以及产物和任务的状态流转，见[套件流程文档](docs/workflow.md)。该文档是阅读导航，具体规则仍以以下权威文件为准。

本套件只有一个编排责任方：`dev-orch` 选择专业 Skill、维护生命周期路线和执行状态；各专业 Skill 对自己的内容与结论负责；`dev-state` 负责控制状态持久化及版本、状态转换、路线结构和跨对象机械一致性。有权限的责任方负责授权、阶段门确认与风险接受。Codex 和 Claude Code 的入口只适配宿主能力，不另行定义专业流程或生命周期语义。

| 要判断的问题 | 权威规则 |
| --- | --- |
| 目标应进入哪个专业阶段、何时结束 | [智能体核心](dev-orch/AGENT.md)与[技能选择条件](dev-orch/references/capability-routing.md) |
| 路线、依赖、阶段门和执行任务如何分开 | [路线与执行投影契约](dev-orch/references/orchestration-interface.md)与[生命周期状态模型](dev-orch/references/lifecycle-state-model.md) |
| 责任转移时传什么、谁接收 | [交接协议](dev-orch/references/handoff-contract.md) |
| 输入变化后哪些结果需要复审 | [失效传播规则](dev-orch/references/invalidation-rules.md) |
| 如何区分通用方法与项目业务规则 | [技能通用性原则](dev-orch/references/document-header.md) |
| 如何评审需求、设计等产物的生成规则，帮助 AI 与开发者在编码前发现偏差 | [文档产物设计原则](dev-orch/references/document-header.md) |
| 专业产物的身份、版本和共同字段 | [产物协议](dev-orch/references/artifact-contract.md)与各专业 Skill 的增量规则 |
| 宿主工具不同或状态服务不可用时如何执行 | [平台映射](dev-orch/references/platform-mapping.md)与[外置状态契约](dev-orch/references/external-state-contract.md) |

只涉及单一专业阶段或简单双阶段时直接执行适用 Skill；跨阶段且需要协调时由 `dev-orch` 建立路线并按[调度协议](dev-orch/references/orchestration-protocol.md)推进。正式责任转移使用现有 `HOF`，任务派发使用现有 `WIT` 或会话内 `SWI`；二者不互相替代，也不创建第二套交接字段。新增规则先确定权威文件，其他入口只链接或说明平台差异。

## 平台兼容

专业流程维护在各目录的 `SKILL.md`，编排核心维护在 `dev-orch/AGENT.md`；Codex 的轻量启动入口位于 `.agents/skills/dev-orch/`。当前优先适配 Claude Code，并保留 Codex 显式启动入口：

- **Codex**：使用 `$dev-orch <任务>` 在普通主会话加载智能体核心；专业 Skill 仍可独立调用。`.codex/agents/dev-orch.toml` 用于派生智能体配置。
- **Claude Code项目模式**：在本仓库或保留 `.claude/skills` 结构的项目中启动，使用 `/dev-orch` 等命令。
- **Claude Code插件模式**：在仓库根目录使用 `claude --plugin-dir .` 加载，使用 `/dev-skills:dev-orch` 等命令。
- **前端接口对接** 使用 `/dev-skills:dev-fia <服务、消费方和契约位置>`，按[对接指南](dev-fia/references/outline.md)和实际消费边界组织文档，不生成前端代码。
- **理解现有业务与实现**可用 `$dev-ctx <功能、业务域或问题>` 或 `/dev-skills:dev-ctx <功能、业务域或问题>`，也可通过 `dev-orch` 选用。默认只读。获准维护的[项目技术指南](dev-ctx/references/technical-knowledge.md)固定从目标仓库 `.context/README.md` 进入，已有权威说明只链接。
- **项目业务规格库**按[业务流程、对象和规则](dev-spec/references/business-knowledge.md)组织已确认规格与已核实现状，固定维护在目标项目根目录的 `.rules/`，从 `.rules/README.md` 按业务能力和场景查阅[现行规格](dev-spec/references/rule-library.md)。默认随需求确认维护提案，验证通过后按授权自动合入并回读完整路径。项目可在 AGENTS.md 声明“关闭规则库自动维护”。也可用 `$dev-spec <能力、场景、流程或规则编号>` 或 `/dev-skills:dev-spec <范围>` 查询版本、预览增量或按授权合入。

`dev-*/agents/openai.yaml` 是专业 Skill 的 Codex 元数据。`.agents/skills/` 提供 `dev-orch`、`dev-ctx`、`dev-spec`、`dev-fix`、`dev-dsn` 的仓库内 Codex 入口。`.claude/skills/*` 是 Claude Code 薄适配器。
[Claude插件清单](.claude-plugin/plugin.json)负责可分发注册。适配层不复制核心流程，平台差异见
[工具兼容规则](dev-orch/references/tool-compatibility.md)。

Claude Code 的 `dev-orch` Agent 只管理控制状态，专业代码或文档工作由独立 `dev-specialist` Agent 执行并登记；Codex 主会话按实际工具权限执行或分派专业任务。具体能力边界见[平台映射](dev-orch/references/platform-mapping.md)。

调度中间状态须保存在项目外。插件内置的 `dev_state` MCP 使用 `${CLAUDE_PLUGIN_DATA}` 或 `DEV_SKILLS_STATE_HOME` 保存
SQLite 状态库；项目中只写入用户已要求或已授权的最终文档、代码、配置或迁移产物。主数据库及可写辅助文件统一接受外置路径和文件别名检查，状态目录须受信任；检查时点及并发替换边界见[外置状态契约](dev-orch/references/external-state-contract.md)。状态服务需要 Node.js 22.5 或更高版本。

## 模块

| 模块 | 责任 | 主要产物 |
| --- | --- | --- |
| [`dev-ctx`](dev-ctx/SKILL.md) | 梳理现有业务、功能衔接与实现证据 | 会话答复、按需任务分析及可复用技术指南 |
| `dev-req` | 需求、规则和验收 | `REQ/RULE/AC` |
| `dev-spec` | 建立业务全景，按场景查询版本化要求与实际行为 | 流程、对象、规则、证据及差异，增量预览和归档引用 |
| [`dev-dsn`](dev-dsn/SKILL.md) | 技术设计，按需展开架构决策 | 按需 `DEC/MOD/FLOW/VAL`，实现级 `DET/DDEC/DATA/MIG/API/EVT/JOB/CFG/DVAL` |
| `dev-fia` | 按契约编写前端对接文档，实现后核对更新，不生成前端代码 | `FIA` |
| `dev-fix` | 缺陷复现、根因诊断、修复协调与回归跟踪 | [缺陷分析与修复报告](dev-fix/templates/fix-report.md) |
| `dev-impl` | 代码、配置、迁移和自动化实现 | `IMP/BUILD`；可读实现进度或交付摘要 |
| `dev-cr` | 独立实现审查、结论与整改复审 | `REV`；可读评审报告 |
| `dev-test` | 测试场景、用例、数据和自动化规格 | `TSC/TC/TDP/TD/TENV/TCOND/AUT` |
| `dev-val` | 测试执行、证据、缺陷和验证结论 | `RUN/EVD/DEFECT/GATE`；可读执行摘要或验证报告 |
| `dev-orch` | 生命周期路线、门禁、追踪、失效、交接与按需调度 | 内部 `CHG/HOF/LCV/WIT/SWI`；用户可读进度 |

各专业 Skill 的编号记录用于套件内部追踪与交接；面向用户的文档按对应的 `references/outline.md` 组织，正文不直接展示内部交互 JSON。

## 推荐主线

了解业务全景、流程和规则先用 `dev-spec` 查已有知识。缺资料或要核实实际行为时用 `dev-ctx` 定向调查。深入一个功能时，沿同一场景对照业务条件、实现依据和实际结果。只查一条技术路径或一个局部问题时，直接回答所问范围。

```mermaid
flowchart TD
    CTX["CTX：按需理解现状"] --> REQ["REQ：G1 需求基线"]
    REQ -->|并行启动| DSN["dev-dsn：技术设计，按需先做概要设计"]
    REQ -->|并行启动| TEST["dev-test：从 REQ/RULE/AC 建立 TSC/TC 草案"]
    DSN -->|有前端对接| API["适用接口契约明确、版本可引用"]
    API -->|并行| FIA["dev-fia：对接文档初稿"]
    API -->|实施输入与授权就绪| IMPL["dev-impl：实现产品代码与适用的测试代码"]
    DSN -->|无需对接且已授权| IMPL
    TEST -->|自动化规格| IMPL
    FIA --> CHECK["dev-fia：按实际候选核对并更新同一份文档"]
    IMPL -->|有对接的产品候选| CHECK
    IMPL --> BUILD["BUILD：本地检查"]
    BUILD --> CR["CR：独立实现审查"]
    TEST -->|可执行人工路径| VAL["VAL：执行测试并形成证据"]
    CR -->|当前候选、适用评审与可执行入口| VAL
    VAL --> GATE["闭环 GATE"]
```

**G1 需求基线确认后，`dev-dsn` 与 `dev-test` 并行启动。** 前者判断设计深度，后者直接根据需求、规则和验收标准设计测试。接口契约、验证点或消费侧场景明确后，只补充受影响的用例。

`dev-impl` 负责产品代码与测试代码，可按输入和文件边界并行推进。`dev-val` 负责实际执行。进入正式验证前须同时具备当前候选、适用评审和人工或自动化执行路径。

**涉及前端对接时，接口契约明确后 `dev-fia` 与已获授权的 `dev-impl` 并行。** `dev-fia` 先按版本化 `API/EVT` 或 OpenAPI 等机器契约编写场景、字段、状态、错误、权限及版本说明。实现完成后，它对照实际候选核对同一份文档，可与 `dev-cr` 并行。无差异保留原文并记录证据，已确认的差异按影响更新，未确认的契约偏差交回责任方。只需对接文档时可直接引用已有契约或可定位的代码证据，独立调用 `dev-fia`。

需要自动化的 `Ready TC/AUT` 由 `dev-impl` 实现为 `IMP(kind=test-automation)`，产品实现与自动化实现均由 `dev-cr` 独立审查。完整实现或跨多个 `IMP` 的候选还应生成绑定当前 `IMP/BUILD`、候选身份和实际差异的人类可读实现交付摘要；该摘要只是只读投影，不新增权威产物或批准结论。进入G5前，每个必选用例必须具有可执行的人工路径，或具有已构建、已评审的自动化实现；最后由 `dev-val` 执行并以闭环 `GATE` 汇总执行、证据、缺陷、逐目标结果、未验证范围和剩余风险。完整验证报告来源于指定版本 `GATE`，未形成 `GATE` 的定向执行摘要来源于 `RUN/EVD/DEFECT`；两者都不形成新的权威产物。并非每个变更都需要所有阶段，跳过、人工执行或评审不适用时必须记录依据和剩余风险。

发布、生产迁移、流量切换、生产恢复和事故治理属于套件外部责任。开发阶段仍应在需求、设计、实现和验证中明确兼容、迁移、可回退性、可观测性及外部交付条件，但不得把这些准备工作描述为已经发布或完成生产验证。

## 技术设计

使用 `$dev-dsn <需求>` 或 `/dev-skills:dev-dsn <需求>`。`dev-orch` 选择技能，由 `dev-dsn` 根据需求、代码和已有决策判断深度。可明确只做概要设计或只做详细设计。普通变更直接交付完整详细设计，局部决策可合册为《技术设计说明书》。复杂项目可按概要设计、公共约定和模块详细设计分册。每个实现单元都要有可定位的正文或有效版本引用，合册、跳过 G2 不缩减详细设计。参见[交付与回归](dev-dsn/references/delivery.md)。

| 实际需求 | 正式路线中的设计阶段 |
| --- | --- |
| 在现有记录查询链路增加筛选条件 | 直接 G3，沿用已核实的职责与契约 |
| 决定由哪个已有模块触发通知，其他边界不变 | 将局部决策写入 G3 |
| 拆分服务并转移数据写入权，需共同确定一致性与恢复策略 | 先 G2 后 G3，两个节点均由 `dev-dsn` 负责 |

未触发 G2 时不创建占位节点或通过记录。阶段门确认和独立评审仍按实际路线执行。

## 调用入口与运行模式

- **专业 Skill 独立调用**：显式调用一个 Skill，使用本地临时编号，保留来源、范围、风险、证据和时间；不宣称正式阶段门或 HOF 已经确认。
- **`dev-orch` 统一入口**：Codex 使用 `$dev-orch <任务>`；Claude Code 使用 `/dev-skills:dev-orch <任务>` 或 `dev-orch` 主会话。智能体依据目标选择专业 Skill；简单任务直接执行，跨阶段且协调有价值时建立或复用路线并调度。专业 Skill 起草 `Prepared HOF`，由 `dev-orch` 登记正式交接，接收方或正式责任系统决定接受或拒绝。

入口之下的 `direct`、`route-only`、`session-coordinate` 和 `durable-coordinate` 是[智能体核心](dev-orch/AGENT.md)定义的运行模式，由目标、授权、宿主能力和持久化需求决定。发布及生产工作不进入本套件调度路线。

`dev-cr` 保持可被“审查实现、审查PR、验收实现”等明确请求隐式发现；普通实现请求不会因此自动扩展为完整评审。
进入调度模式后，适用 `dev-impl` 产生可评审候选并满足路线条件时，`dev-orch` 自动分派独立 `dev-cr` 上下文；
路线遗漏评审、`REV` 未覆盖候选，或既无独立评审又无符合项目政策的补偿控制时，不得进入正式G5。

`dev-ctx/dev-impl/dev-val` 默认要求显式调用，其中后两项属于执行型 Skill。真实数据、外部副作用和风险接受仍需精确目标及项目授权；发布和生产运维不属于本套件能力。

9.6.0 起，按[存量规则核对](dev-orch/references/rule-reconciliation.md)区分历史缺口和本次变化。完整交付的协调检查新增 reconciliation 摘要。多条开发增量需从已确认提案记录 RULEINC.rule_acceptance，旧增量缺失时创建新版本并重新绑定。开发规则合入需在 GATE 提供[逐条验收与证据关系](dev-spec/references/prepare-bundle.md)；在途旧门禁按原测试记录补证或重验，不能从规则条数推断覆盖。存量补录、普通测试和历史版本查询无需构造新门禁。

开发变更按[业务规则影响判定](dev-orch/references/rule-impact.md)核对需求、实际差异与独立评审。规则维护受阻时可继续已授权的普通测试，分别报告验证和维护结果。只读、单阶段请求只返回当前范围的结论与缺口。

10.9.0 起，`dev-spec` 在 `.rules/` 按业务流程区分已确认规格与已核实现状，`dev-ctx` 按需核实实现并在 `.context/` 维护技术指南。各阶段直接复用适用证据。新任务无需创建 CTX 系列制品，旧记录及在途任务保留兼容。

10.8.0 起，按[各技能设计原则](docs/skill-design-principles.md)统一需求、设计、实现、评审、测试、验证和修复的交接。局部修复可复用有效预期与复现证据。8.1 [正式路线](dev-orch/references/orchestration-interface.md)加强需求依赖、设计探针和候选校验。含前端对接初稿的路线须在 G4 实现节点声明产品或测试自动化 IMP。

10.7.0 起，`dev-fia` 提供[前端对接指南](dev-fia/references/outline.md)，按消费场景组织内容。按需补充操作资格、非展示字段、联动与异常恢复。合并[契约来源与证据核实](dev-fia/references/contract-sources.md)说明，统一按[就绪检查](dev-fia/references/readiness-checklist.md)评估联调条件。

10.6.0 起，`dev-dsn` 的[概要设计](dev-dsn/references/architecture-outline.md)按模块职责、数据归属和协作约束组织，列出十类核心图示的生成条件。[详细设计](dev-dsn/references/outline.md)说明程序、契约和处理步骤。维护者可用[技术设计走查样例](dev-dsn/tests/design-review-cases.md)核对两个阶段的图示粒度与评审重点。

10.5.0 起，`dev-dsn` 的[详细设计目录](dev-dsn/references/outline.md)与[评审清单](dev-dsn/references/review-checklist.md)按设计职责组织。项目可沿用自己的标题、顺序和表达方式，按需合并或省略章节。重编时逐项核对验收结果和历史编号的含义。

10.4.0 起，`dev-dsn` 将复杂步骤中的独立判断拆开呈现，用图表区分调用顺序和共享数据的读写关系。[交付前走查](dev-dsn/references/delivery.md)检查分支是否容易定位、各入口能否独立走通。

10.3.0 起，`dev-dsn` 的[详细设计](dev-dsn/references/outline.md)按关键流程组织跨功能协作、状态变化和异常恢复。事务、并发、可靠性与权限控制随相关步骤和契约说明，公共机制按需集中定义，评审仍逐项核对适用要求。

10.2.0 起，`dev-spec` 按业务能力和场景维护已确认的[业务约束](dev-spec/references/rule-library.md)，`dev-req` 交接时也核对未单独编号的约束。`dev-dsn` 用流程图和判定表说明设计主路径与异常分支。

10.1.0 完善了业务规则的归属判断和跨流程一致性检查。维护规则库时，按业务职责、流程目标和判断条件区分复用与新增。参见[业务规则库维护指南](dev-spec/references/rule-library.md)。

9.18.0 起，[dev-spec](dev-spec/SKILL.md) 按业务流程组织规格，沿用已有规则编号和版本协议。需求变更时明确变化与保留的路径，设计、实现、评审和验证共同核对分支与交接条件。合入前走查拟写入的流程，写入后从索引回读实际正文。旧库按本次涉及的范围逐步整理。

9.17.0 将 `dev-hld` 和 `dev-lld` 合并为 `dev-dsn`。旧快照和审计保留原名，在途旧路线按[外置状态契约](dev-orch/references/external-state-contract.md)更新后再执行。

9.16.0 撤销 9.8.0 至 9.12.0 的文档展示规则，需求、概要设计、详细设计和测试文档恢复 9.3.0 的章节结构。文档信息表、前置待确认事项、内部编号隐藏和交付格式检查脚本已移除，内部追踪记录仍按原契约维护。dev-fix、行为回放评测和编排探索限制保留。

9.15.0 限制 [dev-orch](dev-orch/AGENT.md) 定位业务代码的轮数和工具调用次数，明确诊断、跨模块核查与实施的分派条件。Claude 编排代理最多运行 60 轮，预留最后 5 轮汇报进度和阻塞。

9.14.0 完善 [dev-fix](dev-fix/SKILL.md) 的独立诊断、修复交接与跨阶段报告更新，补充专项排查方法和关闭条件。正式诊断节点限定在 G0，Python 和 Node 同步校验。

9.13.0 新增 [dev-fix](dev-fix/SKILL.md)，支持缺陷复现、根因定位、修复交接和回归跟踪。诊断到复测共用一份[缺陷分析与修复报告](dev-fix/templates/fix-report.md)。

9.7.0 将局部执行与正式交付分开加载。有效证据按范围复用，独立评审、实际运行前预检和规则联合校验仍须执行。见[执行效率对比与复测](docs/efficiency.md)。

## 协议与验证

控制面新增产物使用 `DEV-SUITE-8.1`，并兼容 8.0、7.1 和 7.0 开发阶段存量产物；未变更的专业产物可继续使用 8.0。共享规则位于 [产物协议](dev-orch/references/artifact-contract.md)、[状态模型](dev-orch/references/lifecycle-state-model.md)、[交接协议](dev-orch/references/handoff-contract.md)和[失效传播](dev-orch/references/invalidation-rules.md)。

在仓库根目录运行：

```text
python scripts/validate_all.py
```

该命令是本地和CI共用的完整确定性门禁，会执行套件结构、所有现有 Skill 单元测试、`dev-req` PowerShell校验和
`dev-state` Node测试。需要单独定位失败时可运行：

```text
node --disable-warning=ExperimentalWarning --test dev-state/tests/state-store.test.mjs dev-state/tests/mcp-server.test.mjs
python dev-orch/scripts/validate_suite.py
python -m unittest discover -s dev-cr/tests -p "test_*.py" -v
python -m unittest discover -s dev-ctx/tests -p "test_*.py" -v
python -m unittest discover -s dev-fia/tests -p "test_*.py" -v
python -m unittest discover -s dev-dsn/tests -p "test_*.py" -v
python -m unittest discover -s dev-impl/tests -p "test_*.py" -v
python -m unittest discover -s dev-orch/tests -p "test_*.py" -v
python -m unittest discover -s dev-spec/tests -p "test_*.py" -v
python -m unittest discover -s dev-req/tests -p "test_*.py" -v
python -m unittest discover -s dev-test/tests -p "test_*.py" -v
python -m unittest discover -s dev-val/tests -p "test_*.py" -v
powershell -NoProfile -File dev-req/scripts/validate.ps1
```

所有正式JSON产物都可先使用 `dev-orch/scripts/validate_artifact_envelope.py` 检查共享信封；存在模块专用校验器时再执行
模块增量规则。GitHub Actions在Windows和Linux上运行同一完整门禁，避免平台或漏跑造成假绿。

这些测试执行结构契约、验证器和外部状态机行为；场景JSON只是前向评估用例目录，不等同于真实Agent行为已经通过。模块自带的校验器和确定性测试仍不替代独立语义评审、真实测试证据、授权或阶段门确认；支持独立Agent运行的环境还应按场景目录执行前向评估，并把使用的套件版本、输入场景、独立执行上下文和结果摘要作为套件验收证据。
