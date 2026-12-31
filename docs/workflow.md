# Dev Skills 流程与状态流转

本文件是套件的阅读导航：从目标进入专业流程，形成可追踪产物，再完成实现审查和开发验证。局部任务只走必要分支；整套流程止于开发验证，不执行发布、生产迁移、流量切换或生产运维。

这里的流程图概括专业规则，不新增协议、状态或批准权。具体字段、例外及状态条件以链接的权威文件为准；图中的“就绪”“基线”和“通过”均只适用于声明的版本、范围和证据。

## 目录

- [责任与运行模式](#责任与运行模式)
- [整体流程](#整体流程)
- [每个 Skill 的流程](#每个-skill-的流程)
- [状态流转](#状态流转)
- [失效整改与恢复](#失效整改与恢复)
- [落地执行与验证](#落地执行与验证)

## 责任与运行模式

| 责任方 | 负责什么 | 不能据此代替什么 |
| --- | --- | --- |
| 专业 Skill | 产生自己的专业产物、内容结论、证据及交接 | 其他专业结论、外部授权、接收方接受 |
| `dev-dsn` | 判断技术设计深度，说明架构必要性，交付适用的概要或详细设计 | 编排路线、批准阶段门、实施或独立评审 |
| `dev-orch` | 最短充分路线、任务调度、版本核对、交接、失效与阶段门评估 | 代写专业结论、默认确认阶段门或关闭变更 |
| `dev-state` | 外置持久化、乐观版本、事务审计、路线与跨对象机械一致性 | 判断需求正确、证据真实、Agent 存活或授权有效 |
| 有权限责任方 | 接受决策与风险、确认基线和阶段门、确认变更关闭 | 以一个总批准覆盖未声明的候选和范围 |

`dev-orch` 是编排智能体。专业 Skill 也可独立使用，正式任务节点遵循[生命周期路由范围](../dev-orch/references/external-state-contract.md)。

| 模式 | 适用情形 | 状态与输出 |
| --- | --- | --- |
| `direct` | 单一专业阶段或依赖简单的双阶段 | 完成局部任务，保留必要来源与证据，不建正式任务图 |
| `route-only` | 只需规划；执行能力或必要隔离缺失；需要恢复但无状态服务 | 路线、任务包、阻塞与恢复条件；不声称已执行受阻专业工作 |
| `session-coordinate` | 要求当前会话推进，无持久服务且无需恢复 | 会话内 `SWI`；声明 `state_persistence: none` |
| `durable-coordinate` | 要求跨阶段推进，外置状态与执行能力可用 | 版本化 `CHG/HOF/LCV`、`WIT` 及审计 |

权威来源：[编排核心](../dev-orch/AGENT.md)、[平台映射](../dev-orch/references/platform-mapping.md)、[外置状态契约](../dev-orch/references/external-state-contract.md)。

## 整体流程

下图展示一条完整开发路线。已有有效需求或设计可以复用，按目标和授权止于适用阶段。需求基线确认后，`dev-orch` 同批派发 `dev-dsn` 和 `dev-test`。两者使用同一版本的 `REQ/RULE/AC`，互不等待。G2 是否适用仅影响技术设计分支。

```mermaid
flowchart TD
    U["用户目标、范围、约束与授权"] --> O["dev-orch：选择模式和最短充分路线"]
    O --> C{"是否缺少现状事实？"}
    C -->|是| CTX["dev-ctx：As-Is 事实、路径与缺口"]
    C -->|否| REQ["dev-req：REQ / RULE / AC"]
    CTX --> REQ
    REQ -->|G1 后并行启动| DSN["dev-dsn：按架构必要性选择技术设计深度"]
    REQ -->|G1 后并行启动| TEST["dev-test：设计测试场景、用例与自动化规格"]
    DSN -->|涉及前端对接| API["适用 API / EVT 或机器契约明确且可引用"]
    API -->|并行出稿| FIA["dev-fia：场景化对接文档初稿"]
    API -->|实施输入有效且已授权| IMPL["dev-impl：实现产品代码与适用的测试代码"]
    DSN -->|无需前端对接且已授权实施| IMPL
    FIA --> CHECK["dev-fia：按实际差异核对并更新文档"]
    IMPL -->|涉及对接的产品候选| CHECK
    TEST -->|需要自动化：Ready TC / AUT 规格| IMPL
    TEST -->|人工路径：Ready TC 的步骤、数据与预期| VAL["dev-val：执行测试，形成 RUN / EVD / DEFECT"]
    IMPL --> BUILD["BUILD：产品与适用测试代码的本地检查"]
    BUILD --> CR["dev-cr：独立评审产品与适用测试代码"]
    CR -->|当前候选与适用评审结论；自动化路径还需可执行入口| VAL
    VAL --> GATE["G5：闭环 GATE 与确认级别"]
    GATE --> CLOSE["dev-orch 汇总；责任方确认适用门与变更关闭"]
```

`dev-test` 输出测试设计，测试代码由 `dev-impl` 实现，实际测试执行由 `dev-val` 承担。图中将产品代码和测试代码合并到同一个实现职责节点；需要追踪时分别建立产品 `IMP` 和 `IMP(kind=test-automation)`，不要求机械拆成两次 Skill 调用。产品实现可在其设计输入有效后启动，测试设计与代码实现按各自输入就绪程度并行推进。

进入 `dev-val` 时，当前候选、适用评审和可执行测试路径须同时就绪；人工路径不要求先实现自动化代码，也不免除适用的产品实现审查。自动化代码与产品代码并行时不得发生写入冲突。低风险自动化评审不适用时，按项目政策记录责任、依据、剩余风险及重新适用条件。

| 门 | 主要问题 | 主要退出产物 |
| --- | --- | --- |
| G0 | 目标、范围、类型和责任是否可识别 | `CHG` 与路线 |
| G1 | 业务规则和验收是否已确认 | `REQ/RULE/AC` |
| G2 | 需要概要设计时，系统边界、协作、数据归属和关键决策是否明确 | `DEC/MOD/FLOW/VAL` |
| G3 | 详细设计中的机制、字段、契约、迁移及验证点是否足以编码 | `DET/DDEC/DATA/MIG/API/EVT/JOB/CFG/DVAL` 和适用的局部决策 |
| G4 | 产品与适用自动化是否可构建并经过独立评审 | `IMP/BUILD/REV` 与实际差异 |
| G5 | 必选测试、环境、数据、候选和证据是否闭环 | `RUN/EVD/DEFECT/GATE` |

G3 基线确认前，可在授权范围内用隔离探针验证具体设计假设。

```mermaid
flowchart LR
    L["dev-dsn 的具体 DDEC / DVAL"] --> P["G3 design-probe：dev-impl 隔离探针"]
    P --> V["G3 design-validation：dev-val 形成 RUN / EVD"]
    V --> D["dev-dsn 核对证据，必要时修订设计"]
```

探针与验证绑定同一版本化 `DVAL`；只验证技术假设，不修改产品候选、正式契约或真实外部状态，不产生正式 G5 `GATE`。

权威来源：[产物协议与追踪链](../dev-orch/references/artifact-contract.md)、[阶段门](../dev-orch/references/lifecycle-state-model.md)、[路线与执行投影](../dev-orch/references/orchestration-interface.md)。

## 每个 Skill 的流程

### dev-spec 维护项目业务规格库

从项目全景按业务目标进入跨能力流程，或按对象、场景定位约束。按[业务知识维护指南](../dev-spec/references/business-knowledge.md)全局初始化、深入指定流程或逐步补全。正式要求与特定版本的已核实现状可以共用正文，分别保留确认依据和实现证据，分歧就近说明。

获准建档或刷新现状时，只维护观察范围和导航并回读，不产生正式增量。新增入口可能改变已知覆盖范围。现状获得业务确认后，按既有要求补录或产品变更分别处理。

按能力和场景查阅指定版本的[业务约束](../dev-spec/references/rule-library.md)，核对开发时应保持的行为及变更影响。涉及[业务流程](../dev-spec/references/rule-library.md)时沿分支核对结果与交接。规则编号用于精确修改和验证，需求用于追溯变化依据。简单流程在同一个 `rules.md` 分节，复杂流程可拆分。没有先后关系的判断可用决策表。已有库按触及范围整理，不强制迁移历史。

| 时点 | 如何核对流程 |
| --- | --- |
| 需求确认 | 对照基准和目标，说明新增、变化、保留和退出的路径。仅改变交接条件也可能改变业务行为。未确认的分支标出断点。 |
| 设计、实现与验证 | 以同一版本的确认场景核对上下游交接、共享规则的其他使用处及保留分支。检查实际业务结果，逐条验收映射只证明已列出的对应关系。 |
| 规则合入 | 按[合入检查](../dev-spec/references/merge-workflow.md)走查拟合入正文，写后从索引重新读到业务结果。遗漏、断链或部分写入时报告实际范围，修复并复核后再确认完成。 |

规则库固定维护在目标项目根目录的 `.rules/`，从 `.rules/README.md` 查询。默认启用，可在项目 AGENTS.md 中声明“关闭规则库自动维护”。直接调用 dev-req 也会在确认规则变化后自动调用 dev-spec，在授权范围内初始化索引并保存提案。dev-impl 提供实现候选，由 dev-spec 绑定，dev-val 在门禁前复核绑定，通过后自动触发获授权的合入。存量补录时，`dev-ctx` 梳理候选规则及对应场景的证据，`dev-req` 核实业务确认，已确认条目交 `dev-spec` 补录。开发变更由 `dev-req` 基于指定规格版本形成增量，合入须有同一候选、增量版本和条目范围的当前有效 `Pass`。有限例外须逐项授权并纳入总体门禁，不能单独替代通过结论。`dev-spec` 提供查询、预览以及获授权的合入和归档。已归档条目按不可变 Git 版本或可信外部快照及稳定规则编号定位；后补规则通过不可变发布映射关联旧发布版本，归档使用项目内唯一身份。线上适用范围由外部发布依据确认。该能力可独立执行，也可由 `dev-orch` 协调为 G0–G5 路线外的交付操作。 [dev-spec](../dev-spec/SKILL.md)

套件自动收集和整理现有证据并复用覆盖当前范围、仍有效且来源可信的业务确认，不重复要求人工确认；缺失、冲突或超出确认范围的部分保留为待确认，其余可独立处理。存量补录、改变业务语义的规则变更和不改变语义的文档修订按各自条件处理；补录使用既有系统版本和适用证据，规则变更使用候选验证门禁，纯文档修订不自动触发规则变更门禁。结构校验不验证外部确认、证据或发布事实的真实性。

`RULEINC` 的生命周期为 `Draft → ReadyForMerge → Merged`，另有 `Blocked`、`Superseded` 和只用于冲突留痕的 `MergeConflict`。`ReadyForMerge` 只表示增量具备送审结构。规则变更合入前必须用联合校验器同时核对增量与 `GATE`；门禁的 `rule_increment_ref`、`candidate`、`base` 和 `rule_entry_scope` 必须与同一增量逐字段、按顺序一致；`rule_version` 只表示门禁政策版本。规则变更合入完成复核必须显式传入 `--gate`，且归档 `gate_ref` 和 `evidence_refs` 必须解析到该精确版本门禁及其证据。普通 8.x `GATE` 的 `target_results` 与 `validation_targets` 按集合核对，顺序变化保持兼容；rule-bound `GATE` 额外要求顺序完全一致。必须传入门禁引用的全部 `EVD` JSON，按精确 `id@version`、候选、环境和新鲜度复核。存量补录使用 [dev-spec 补录契约](../dev-spec/references/rule-library.md) 记录既有版本和依据，不伪造产品候选及门禁。

合入前须提供门禁引用的全部 `EVD`，并以本次校验时间核对证据和适用风险接受的有效期。`--preview` 用于审阅绑定。历史复核按原门禁评估时间检查有效期。

合入后应生成引用 `Merged RULEINC` 的 `Prepared HOF` 或等价影响通知，并交由 `dev-orch` 评估失效传播。影响通知未创建或未登记时，只能记录“文档已写入、传播待完成”，不能声称下游已失效或已恢复。

各图描述“输入 → 专业处理 → 出口/交接”。进入正式协调时由 `dev-orch` 管理控制状态；独立调用通常只输出本专业结果与交接项，不擅自串联下游。

### dev-ctx 理解现有业务与实现

已有业务知识足以回答导览和规则问题时，由 dev-spec 直接回答。需要发现遗漏、了解当前实现或技术机制时再由 dev-ctx 核实。先明确问题范围、用途、适用版本和可读取的资料。按目标选择说明方式，章节和图示按需使用。

| 想了解什么 | 如何回答 |
| --- | --- |
| 业务导览 | 从业务目标出发，说明谁使用哪些功能、各环节如何交接、最终得到什么结果。 |
| 功能深度分析 | 沿同一场景说明触发条件、业务判断和各分支的结果，在对应步骤定位实现与运行证据，指出口径与实际行为的差异。 |
| 技术路径 | 从指定入口追踪关键调用、状态与数据变化、副作用和失败处理，标出可核查的位置。 |
| 局部问答 | 直接回答所问条件或分支，附相关依据、适用范围和仍无法判断的部分。 |

独立了解现状用 `direct`。纯技术定位从目标实现切入。业务查询可直接读取 `.rules/README.md`。实现影响需要分析时，从真实入口和数据使用方反查遗漏，不将已有文档当成全部路径。没有知识库也可以继续调查。

| 信息 | 责任和交付 |
|---|---|
| 项目业务知识 | dev-spec 维护 `.rules/`。已有分析按适用范围直接采用，缺少哪段证据就补查哪段 |
| 通用技术机制 | dev-ctx 经授权维护 [技术指南](../dev-ctx/references/technical-knowledge.md)，固定入口 `.context/README.md`。已有权威文档只链接 |
| 当前任务的路径和影响 | 默认会话交付，确需跨会话复用时按授权随任务保存，已有设计充分时直接引用 |

实施、修复、评审或验证发现知识受到影响时，沿用已有交付按[知识反馈](../dev-orch/references/rule-reconciliation.md)定向处理。

例如调整查询范围时，业务可见性查规则库，过滤机制查技术指南，当前导出是否绕开过滤由 dev-ctx 定向调查。两处写入权限独立，证据与差异可直接复用。普通任务按[消费者需要](../dev-ctx/references/consumer-views.md)判断证据，不创建上下文专用制品。正式责任转移和失效通知沿用交接协议。历史记录与旧协议在途任务按[原契约](../dev-ctx/references/context-package.md)解释。

### dev-req：确认业务目标与验收

输入是业务目标、权威资料和当前已确认结论；As-Is 可辅助发现问题。实现反向需求先形成临时 `CAND`，获得确认后再形成正式需求。

```mermaid
flowchart LR
    A["业务输入 / As-Is 证据"] --> B["分离已确认、推断、待确认与冲突"]
    B --> C["目标、角色、对象、流程、规则与业务结果"]
    C --> D["权限、异常、兼容与 AC"]
    D --> E{"核心语义已确认且可验收？"}
    E -->|是| F["REQ / RULE / AC 基线输入"]
    E -->|否| G["需求草案、候选及优先确认问题"]
    F --> H["技术设计 dev-dsn"]
    F --> I["测试设计 dev-test"]
```

业务目标、状态、规则或数据口径存在未解决 P0 时保持草案。需求正文不包含类、表、接口字段或实现代码；确认部分可继续形成局部结果，不把合理推断升级为承诺。

权威来源：[dev-req](../dev-req/SKILL.md)、[需求输出契约](../dev-req/references/output-contracts.md)。

### dev-dsn 技术设计

[dev-dsn](../dev-dsn/SKILL.md) 从已确认的 `REQ/RULE/AC`、现状证据、有效契约和决策出发，核对职责、写入权、协作方式、失败恢复和质量约束。是否需要概要设计取决于尚未解决的架构问题。没有单独的概要文档也可以直接开展详细设计。

```mermaid
flowchart TD
    A["dev-dsn 核对范围和有效证据"] --> S{"用户限定设计范围？"}
    S -->|只做概要| H["仅 G2，交付概要后停止"]
    S -->|只做详细| D["仅 G3，复用有效边界并标出受阻部分"]
    S -->|按需设计| B{"还有哪些架构问题？"}
    B -->|现有边界足够| G["直接 G3，细化实现单元与验证点"]
    B -->|局部取舍可独立解决| L["局部决策随 G3 交付"]
    B -->|系统性决策相互制约| C["先 G2，明确边界、权威数据与协作"]
    C -->|正式路线待适用 G2 确认| F["再 G3，引用已接受决策和版本"]
```

例如，沿现有查询链路增加筛选条件，直接从 `AC` 追踪到 `DET` 和 `DVAL`。若只需选定由哪个已有模块触发通知，选择依据与验证点随 G3 交付，显著架构取舍记 `DEC`，模块内部机制记 `DDEC`。若拆分服务并转移写入权，需一并确定一致性与恢复责任，才先做 G2 再做 G3。

| 范围 | 设计内容与交付依据 |
| --- | --- |
| G2 概要 | 按[概要设计指南](../dev-dsn/references/architecture.md)说明整体技术方案，把每项能力对应到责任模块，沿核心场景核对协作、数据权威和失败后果。按[概要目录](../dev-dsn/references/architecture-outline.md)组织，依据[概要交付](../dev-dsn/references/architecture-delivery.md)核对 `DEC/MOD/FLOW/VAL`、模块级详设输入及约束 |
| G3 详细 | 沿调用链说明[实现单元](../dev-dsn/references/implementation-unit.md)、核心方法、数据读写、契约、并发、异常、迁移与回滚。按[详细目录](../dev-dsn/references/outline.md)组织内容，依据[详细交付](../dev-dsn/references/delivery.md)核对 AC、实现落点、可观察结果和验证点 |

已有架构能够满足要求时直接交付详设。程序级开发计划随 G3 交付。评审时从实际输入推演关键分支和可观察结果。即使项目合并章节、调整标题或改用文字说明，也按同一需求和约束核对结论。

局部决策可合册为《技术设计说明书》。复杂项目可按概要、公共约定和模块详细设计分册。详设从模块任务进入具体 `DET` 正文或有效的原设计引用，保留跨对象状态联动、核心算法、失败路径与验证依据。

各模块可以独立调度，共用同一版架构输入。按[状态契约](../dev-orch/references/external-state-contract.md)核实设计上游的实际版本。按模块汇总交付范围，避免将某一册完成当作全部完成。合册时分别标明各部分的基线状态，内部细化沿用编号和版本引用，不创建同一技能给自己的 HOF。只做详细设计时，未决架构问题只阻塞受影响部分，说明解除条件。业务结果缺失交回 `dev-req`，不以技术取舍代定业务规则。

`VAL/DVAL` 记录验证目标，设计时标为 Planned。决策的 Validated 和目标的 Passed、Failed、Blocked 需要对应版本与环境的执行证据。用例和自动化规格归 `dev-test`，代码归 `dev-impl`，独立实现评审归 `dev-cr`。设计结论不授予写入、执行或批准权限。

### dev-fia：形成消费方对接说明

只需文档时可直接交给 `dev-fia`。给出服务、消费方、环境、业务语义来源与存量契约，缺少机器契约时可用可定位的代码证据说明现状，标明未知与待确认项。无需先做技术设计或安排新实现。

完整路线中，适用契约明确后 `dev-fia` 与获授权的产品 `dev-impl` 并行。只要对接范围的版本可引用就能出稿，无需等待整份设计完成。初稿和实际候选齐备后再次派发 `dev-fia`，可与 `dev-cr` 独立并行。

```mermaid
flowchart LR
    A["API / EVT / 机器契约与业务来源"] --> B["核对身份、版本、权威与漂移"]
    B --> C["按消费场景组织操作、字段、状态与错误"]
    C --> D["权限、异步最终性与版本组合"]
    D --> E{"是否有语义缺口？"}
    E -->|是| F["返回实际权威模块；保留阻塞与可继续范围"]
    E -->|否| G["FIA 与联调就绪评估"]
    G -->|只需文档| H["交接消费方 / TEST，按授权确认基线"]
    G --> I{"实现后核对 FIA、契约和候选实际差异"}
    J["dev-impl：IMP、构建与实际差异证据"] --> I
    I -->|一致| K["记录核对证据，沿用原版本"]
    I -->|有依据的变化| L["增量修订同一 FIA，更新相关示例与清单"]
    I -->|未确认漂移| F
    K --> H
    L --> H
```

未确认的实现漂移使相关结论进入 `NeedsReview`，阻塞受影响范围，修订候选后重新核对。协议事实、业务语义与消费建议分开，不生成前端代码，不改写后端契约。可评审 FIA 的契约引用应绑定版本或不可变身份；基线确认保留责任人、时间、范围和依据。产物状态与联调就绪评估是不同维度，Ready 不表示联调已通过。

权威来源：[dev-fia](../dev-fia/SKILL.md)、[FIA 产物契约](../dev-fia/references/output-contract.md)。

### dev-fix：诊断缺陷与跟踪修复

用 `$dev-orch 只分析任务偶发重复执行，不修改代码` 获取诊断报告。用 `$dev-fix 修复分页末页遗漏并回归` 启动修复。独立诊断与报告由 dev-fix 完成，要求实施时主会话自动接续 dev-orch。专业子任务仅返回证据。正式路线将诊断放在 G0，已确认的根因可以复用。实施、独立评审和验证继续遵循 G4、G5 的适用条件。

[技能说明](../dev-fix/SKILL.md)与[报告模板](../dev-fix/templates/fix-report.md)覆盖快速修复、标准修复和深度诊断。

### dev-impl：实施并形成可评审候选

输入为已基线高风险设计，或适用低风险最小实现输入；自动化实现还需要稳定 `TC/AUT`。

```mermaid
flowchart LR
    A["设计 / 最小输入 / AUT 与允许范围"] --> B["核对工作区、现状、保持项与影响"]
    B --> C["拆 IMP；建立回归保护"]
    C --> D["最小实现与差异检查"]
    D --> E["本地检查与 BUILD"]
    E --> F{"实现可评审且证据充分？"}
    F -->|是| G["IMP、BUILD、实际差异与交付摘要"]
    F -->|否| H["分类失败、Blocked / 设计偏差交接"]
    G --> I["交接独立 CR"]
```

实现过程不能静默修改业务、架构或测试预期。产品和测试代码分别记录 `IMP`；本地 BUILD 不等于正式 EVD。Reviewed/Integrated 要有适用评审或集成证据，作者自查不产生独立批准。

权威来源：[dev-impl](../dev-impl/SKILL.md)、[实现与构建模型](../dev-impl/references/implementation-unit.md)。

### dev-cr：独立核对实际实现

输入为精确候选或 base/head、实际差异、IMP/BUILD、上游需求设计及独立性证据。

```mermaid
flowchart LR
    A["候选、差异、上游与独立性"] --> B["锁定实际范围和影响面"]
    B --> C["正确性、完整性、设计落实与工程风险"]
    C --> D["发现：位置、触发、证据、影响和责任"]
    D --> E{"批准条件满足？"}
    E -->|是| F["REV Approved；交接 VAL"]
    E -->|需整改| G["ChangesRequested；交接 IMPL"]
    E -->|依据不足| H["Blocked 与补证条件"]
    G --> I["新候选与新证据"]
    I --> B
```

默认只读。评审者与实现者身份和上下文须独立；不能隔离时按契约保留 NotEstablished，只有符合项目政策的充分 CompensatingControls 才可能支持批准。复审读取实际新差异并保留旧 REV，不仅根据作者回复关闭问题。

权威来源：[dev-cr](../dev-cr/SKILL.md)、[独立性契约](../dev-cr/references/output-contracts.md)、[复审](../dev-cr/references/re-review.md)。

### dev-test：设计可执行测试与自动化规格

G1 确认后与 `dev-dsn` 并行启动。依据 `REQ/RULE/AC` 及历史风险起草业务用例，不等待接口或架构定稿。后续按契约、验证目标、FIA 和实现变化细化相关用例，未决字段仅影响依赖它们的就绪判定。

```mermaid
flowchart LR
    A["需求、AC 与风险"] --> B["覆盖模型与 TSC"]
    B --> C["TC、数据分区、环境与条件"]
    C --> D["步骤、独立 oracle、预期、隔离与清理"]
    D --> E{"Ready 条件满足？"}
    E -->|否| F["Draft / NeedsReview；语义缺口返回权威模块"]
    E -->|是| G{"人工或自动化路径？"}
    G -->|人工| H["执行准备交接 VAL"]
    G -->|自动化| I["AUT Ready 交 IMPL，再经 CR 到 VAL"]
```

`dev-test` 不执行测试、不写测试代码、不创建数据或修改环境。AUT Ready 只表示规格足够实现；正式 G5 自动化路径还需要当前代码、BUILD、REV 和可用入口。未知业务预期不能直接从现有实现或测试复制成 oracle。

权威来源：[dev-test](../dev-test/SKILL.md)、[测试产物契约](../dev-test/references/output-contracts.md)。

### dev-val：执行、保留证据并聚合门禁

输入为批准测试、当前候选、有效评审、环境、数据、预期来源和精确执行授权。

```mermaid
flowchart LR
    A["测试、候选、环境、规则与授权"] --> B["就绪、安全边界与执行计划"]
    B --> C["RUN：执行与全部尝试"]
    C --> D["EVD：观察、原始定位器、版本与环境"]
    D --> E{"失败或证据缺口？"}
    E -->|是| F["分类 DEFECT；交接责任方与复测"]
    E -->|否| G["按 VAL / DVAL 聚合"]
    F --> G
    G --> H["定向执行摘要，或正式 G5 的 GATE"]
    H --> I["责任方确认；保留未验证范围、风险与失效条件"]
```

不修改实现或预期来促成通过。Valid EVD 必须有可用观察和原始定位信息；规范化报告保留首败、重试和原始报告引用。最终一次通过不自动说明稳定通过；历史失败次数也不直接替代当前逐目标门禁规则。

权威来源：[dev-val](../dev-val/SKILL.md)、[证据模型](../dev-val/references/evidence-model.md)、[门禁聚合](../dev-val/references/gate-evaluation.md)。

### dev-orch：选择、调度、核对与收敛

输入为用户目标、范围、现有产物、宿主能力和授权。只对需要协调的工作建立路线。

```mermaid
flowchart LR
    A["目标与可用基线"] --> B["选模式与最短充分路线"]
    B --> C["评估适用性、依赖、进入与停止条件"]
    C --> D["直接执行，或 WIT / SWI 派发"]
    D --> E["专业 Skill 返回产物与证据"]
    E --> F["核对身份、版本、范围、指纹和交接"]
    F --> G{"是否有失效、冲突或缺口？"}
    G -->|是| H["停止受影响分支；交接 / 后继路线"]
    H --> C
    G -->|否| I{"还有适用任务？"}
    I -->|是| D
    I -->|否| J["调度收敛；汇总门禁和责任方确认"]
```

新写技术设计节点只用 `dev-dsn`，阶段限定为 G2 或 G3。按[技术设计深度与路线](../dev-orch/references/orchestration-interface.md)选择适用节点。系统性变化需要两阶段时，分别分配 `node_id`，在 G3 声明对相应 G2 的依赖。未选 G2 时不建占位节点或通过记录。若设计判断改变了阶段或依赖，先评估 `route_change_request`，采纳后创建后继 LCV 再调度。

正式路线不保存 Agent、并行组或尝试次数，这些属于执行投影。专业内容归对应 Skill，ORCH 不能用调度完成推导阶段门确认或 CHG 关闭。并行要同时满足依赖与写入互斥。实现候选就绪后自动派发其适用独立评审。

权威来源：[编排核心](../dev-orch/AGENT.md)、[调度协议](../dev-orch/references/orchestration-protocol.md)。

## 状态流转

### 状态维度与执行约束

下面分为专业语义状态与状态服务强制转换。专业语义由 Skill 和责任方依据证据维护；脚本只检查声明的最低结构与交叉规则，不能认证外部事实。

| 维度 | 示例 | 判断重点 |
| --- | --- | --- |
| 产物状态 | FIA Baselined、REV Approved、EVD Valid | 当前产物结论是什么、由谁形成、适用什么版本 |
| 就绪评估 | FIA Ready / ConditionallyReady / Blocked | 是否具备特定下一步的输入条件 |
| 阶段门评估 | Pass / Fail / Blocked / Expired / NotAssessed | 当前目标是否满足明确聚合规则 |
| 确认级别 | Suggested / Confirmed | 是否已有有权限责任方的确认记录 |
| 调度状态 | WIT Completed、coordination Completed | 任务是否收尾，不代表专业结论通过 |

`Suggested → Confirmed` 不是评估结果的升级：Confirmed Fail 仍是失败，Suggested Pass 仍只是建议。正式确认保留责任人、带时区时间、范围和依据。输入变化后重新评估，不自动沿用原确认。

### CHG、LCV 与 HOF：生命周期控制

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Active
    Draft --> Cancelled
    Draft --> Superseded
    Active --> Completed
    Active --> Cancelled
    Active --> Superseded
    Completed --> Superseded
    Cancelled --> Superseded
```

此图为 CHG。终态不得重新打开；归档只附加记录，不生成 Archived 状态。ORCH 记录状态，Completed 还须适用阶段门、交接和失效已处理且存在有权限责任方确认。状态服务强制转换与版本检查，不自行判断这些专业前提。

LCV 每个变更至多一个 Current。修改路线时创建新编号，旧 Current → Superseded 与新 Current 创建在同一事务完成。旧视图内容不原地改写，不恢复 Superseded。技术设计合并前的快照与审计仍可按原名读取。恢复涉及已停用技能的任务前须建立有效后继路线，不直接重派旧节点或沿用旧批准。

```mermaid
stateDiagram-v2
    [*] --> Prepared
    Prepared --> Acknowledged
    Prepared --> Accepted
    Prepared --> Rejected
    Prepared --> Superseded
    Acknowledged --> Accepted
    Acknowledged --> Rejected
    Acknowledged --> Superseded
    Accepted --> Superseded
    Rejected --> Superseded
```

此图为 HOF。来源方只能创建 Prepared；目标责任方可直接接受或拒绝，Acknowledged 只是可选收件留痕。内容变化创建后继编号并保留替代关系，不能覆盖已有决定。

权威来源：[状态模型](../dev-orch/references/lifecycle-state-model.md)、[交接协议](../dev-orch/references/handoff-contract.md)、[状态服务契约](../dev-orch/references/external-state-contract.md)。

### 历史 CTX、需求设计、FIA 与测试规格：专业基线

| 对象 | 语义流转 | 责任与转换条件 |
| --- | --- | --- |
| 旧协议 CTX / CTXF / CTXP | Draft → Ready → PotentiallyStale → Ready 或 Stale；任一现存状态可 Superseded | dev-ctx 核验证据和新鲜度；Ready 不表示全系统已理解 |
| 旧协议 CTXG | Open → Resolved 或 Superseded | dev-ctx 保留解决结论和证据，按消费者/分支局部阻塞 |
| 需求和设计文档 | Draft → Reviewed → Baselined → Superseded 或 Deprecated | 专业责任方检查内容，基线须满足确认条件；不能以实现存在补业务确认 |
| DEC / DDEC | Proposed → Accepted → Validated → Superseded 或 Deprecated | 接受需适用决策权，Validated 需对应有效验证证据 |
| FIA | Draft → ReadyForReview → Baselined → NeedsReview → ReadyForReview 或 Baselined；任一现存状态可 Superseded/Deprecated | dev-fia 管理；Baselined 需责任方、时间、范围和依据 |
| TC / AUT | Draft → Ready → NeedsReview → Ready 或 Superseded/Deprecated | dev-test 管规格；变化后复审，不能拿旧执行结果维持就绪 |
| 自动化门禁启用 | NotEnabled → Enabled → Quarantined 或 Disabled；之后 Enabled 或 Deprecated | dev-val 或质量责任方确认，与 AUT 规格和代码实现状态分开 |

`PotentiallyAffected` 是失效调查的影响标记，不应无条件当作所有专业类型的原生状态。旧协议中 CTXF/CTXP 的 status 与 freshness 需自洽；是否 Eligible 还要按当前消费者与开放 CTXG 聚合判断。

权威来源：[统一状态模型](../dev-orch/references/lifecycle-state-model.md)、[CTX 子制品](../dev-ctx/references/context-artifacts.md)、[FIA 契约](../dev-fia/references/output-contract.md)、[测试规格模型](../dev-test/references/test-case-model.md)。

### IMP、BUILD 与 REV：实现和独立评审

```mermaid
stateDiagram-v2
    [*] --> Planned
    Planned --> InProgress
    InProgress --> Implemented
    Implemented --> Reviewed
    Reviewed --> Integrated
    Planned --> Blocked: 记录阻塞前为 Planned
    InProgress --> Blocked: 记录阻塞前为 InProgress
    Blocked --> Planned: 解除阻塞且原状态为 Planned
    Blocked --> InProgress: 解除阻塞且原状态为 InProgress
    Planned --> Aborted
    InProgress --> Aborted
    Blocked --> Aborted
    Planned --> Superseded
    InProgress --> Superseded
    Blocked --> Superseded
    Implemented --> Superseded
    Reviewed --> Superseded
```

此图为 IMP 的主路径、阻塞恢复、中止与替代路径。Blocked 必须记录阻塞前状态、原因、影响范围和解除条件；条件满足后只回到记录的原 Planned 或 InProgress，不任意跳到其他活动状态。

只有 Planned、InProgress、Blocked 可进入 Aborted，表示停止且不计划继续。Planned、InProgress、Blocked、Implemented、Reviewed 可进入 Superseded，必须引用后继 IMP；Integrated 不属于这两类异常入口。中止与替代均保留历史，不复用编号。

| 对象 | 流转 | 必需证据或限制 |
| --- | --- | --- |
| BUILD | Planned → Running → Passed / Failed / Blocked / Aborted | 当前实现和候选、环境、实际命令及退出结果；Passed 不替代正式验证 |
| REV | Planned → InReview → Approved / ChangesRequested / Blocked / Superseded | 实际范围、精确候选、独立性、发现处置与限制 |
| 评审整改 | ChangesRequested → 实现整改 → 新差异与新 BUILD → 新版本或后继 REV | 不把作者回复直接当修复证据，不覆盖旧评审 |
| 旧批准失效 | 候选或关键依据变化 → 评估影响 → Superseded 或复审 | 对新候选重新建立覆盖，不自动继承 Approved |

Reviewed 要引用适用 Approved REV 或项目等价独立证据。若只能自查，记录独立性缺口；符合政策的补偿控制必须明确，不能只换一个评审者名称。

权威来源：[实现模型](../dev-impl/references/implementation-unit.md)、[评审模型](../dev-cr/references/review-model.md)、[整改复审](../dev-cr/references/re-review.md)。

### RUN、EVD、DEFECT 与 GATE：执行与验证

```mermaid
stateDiagram-v2
    [*] --> Planned
    Planned --> Ready
    Ready --> Running
    Running --> Passed
    Running --> Failed
    Running --> Blocked
    Running --> Aborted
```

此图为 RUN 正常执行主线；实际安全阻断、取消和重试还须按执行模型记录，不能在缺少执行时标记 Passed。一次执行的所有尝试保留，重新执行不抹掉首次失败。

| 对象 | 状态或流转 | 责任与条件 |
| --- | --- | --- |
| EVD | Valid → Expired 或 Revoked | dev-val 核对候选、环境、预期、原始定位与有效期；过期或撤销不用于通过门禁 |
| DEFECT | Open、Triaged、Resolved、Closed、Superseded | dev-val 管理失败记录，按分类交接；修复与复测证据支撑解决/关闭，保留旧记录 |
| VAL / DVAL | Planned → Passed / Failed / Blocked | 目标由 dev-dsn 定义，非 Planned 结论由适用执行证据支持 |
| GATE | NotAssessed、Pass、Fail、Blocked、Expired | dev-val 按当前 VAL/DVAL 规则聚合；输入或规则变化形成新版本或后继 |
| GATE 确认 | Suggested / Confirmed | Confirmed 需有权限责任方的完整确认记录，与 Pass/Fail 独立 |

DEFECT 和 GATE 的状态集合不意味着任意状态间都允许无条件跳转。GATE 不是 RUN 的后续执行状态：它引用多个 RUN/EVD/DEFECT，必须保留逐目标结果、未验证范围、风险接受、失效与复测条件。未提供聚合规则时保持 NotAssessed 或 Blocked，不自创通过率阈值。

权威来源：[验证产物](../dev-val/references/output-contracts.md)、[执行模型](../dev-val/references/execution-model.md)、[失败治理](../dev-val/references/failure-governance.md)、[门禁评估](../dev-val/references/gate-evaluation.md)。

### WIT、Agent Run 与 Promotion：执行控制

```mermaid
stateDiagram-v2
    [*] --> Prepared
    Prepared --> Running: work_claim
    Prepared --> Cancelled: work_cancel
    Running --> Completed: work_complete
    Running --> Blocked: work_complete
    Running --> Failed: work_complete
    Running --> Cancelled: work_complete
    Blocked --> Running: work_claim 重试
    Blocked --> Cancelled: work_cancel
```

WIT 由 ORCH 拥有。认领和成功完成前核对当前节点及依赖闭包指纹；NotApplicable 目标不得准入。Blocked 可在输入和路线仍有效时重试；Completed/Failed/Cancelled 不重置，后续工作使用新编号与追踪关系。

Agent Run 首次绑定为 Running，只能绑定当前 WIT 的认领 Agent、输入指纹与 `claim_version`；已有 run_id 不重绑。WIT 收尾与对应 Running Run 同事务收敛为相同结果。重试即使复用 Agent，也要新 run_id 和新认领版本；记录状态不证明宿主运行已经停止。

Promotion 是可选的写入登记：Prepared → 专业上下文完成已授权写入并核对路径/哈希/证据 → Confirmed。状态服务本身不复制文件；prepare 不增加写入授权，confirm 不代替实际写入，不把此流程套在每次普通编辑上。

权威来源：[外置状态契约](../dev-orch/references/external-state-contract.md)、[状态存储实现](../dev-state/server/state-store.mjs)。

## 失效整改与恢复

```mermaid
flowchart TD
    A["上游版本、语义、范围、环境或规则变化"] --> B["记录旧/新身份与变化证据"]
    B --> C["定位直接和间接消费者，标记潜在影响"]
    C --> D["停止受影响运行并核验宿主状态"]
    D --> E{"能确认影响与实际停止？"}
    E -->|否| F["阻塞相关分支，保留未知；独立分支可继续"]
    E -->|是| G["专业判定：NeedsReview / Stale / Expired 等"]
    G --> H["保留历史与 Prepared HOF；必要时创建后继 LCV"]
    H --> I["补决策、重新实现、复审或重执行"]
    I --> J["以新版本证据重算阶段门与确认范围"]
```

1. 不因追踪链相邻就宣告全部失效；先判断语义与范围影响。
2. 实现问题回 dev-impl，业务语义回 dev-req，架构和实现机制回 dev-dsn，测试预期回 dev-test。
3. 交接被拒绝时保留 Rejected，停止依赖分支并评估后继路线。
4. 使用工作项接口收尾 WIT/Run，通用失效接口不能绕过认领、取消或运行关闭。
5. 恢复时先核对工作区、Current LCV、产物版本、开放 HOF、WIT/Run 和宿主实际运行。
6. 派发窗口中断、缺少 Run 或数据库状态不等于“从未执行”；无法核验时不重复派发。
7. 相关节点与依赖未变化时，可保留有效工作；不因无关路线摘要更新机械重跑。

权威来源：[失效规则](../dev-orch/references/invalidation-rules.md)、[调度协议](../dev-orch/references/orchestration-protocol.md)。

## 落地执行与验证

正式产物先检查[统一信封](../dev-orch/scripts/validate_artifact_envelope.py)，再运行适用专业验证器。结构有效不等于专业正确；状态服务持久化也不表示已获基线、风险或阶段门批准。

| 检查层 | 能证明什么 | 不能据此宣称什么 |
| --- | --- | --- |
| 文档与套件结构检查 | 入口、引用及静态契约保持一致 | Agent 已按流程行动 |
| 专业产物验证器 | 已实现的字段、状态及跨字段约束有效 | 外部证据真实、覆盖充分、业务正确 |
| dev-state 测试 | 已覆盖机械不变量、事务、并发及路径边界行为 | 宿主执行恰好一次、跨会话恢复已成功 |
| 独立专业评审 | 声明候选和范围内的专业结论 | 未检查部分或其他版本也通过 |
| 宿主前向验收 | 固定宿主、输入和场景下的实际流程行为 | 所有宿主和所有路线都可靠 |

本地与 CI 的完整确定性入口：

```text
python scripts/validate_all.py
```

真实行为验收按[前向验收目录](../dev-orch/tests/forward-evaluation.md)运行并保留宿主版本、套件版本、输入、独立上下文身份、工具摘要和结果。未运行的场景继续标记 NotRun，受阻场景标记 Blocked；不能以结构测试全绿替代端到端验收。

面向用户交付可读需求、设计、实现摘要、评审报告和验证报告；内部 JSON 留给追踪与交接。最终说明当前候选、已覆盖范围、未验证范围、风险、确认级别与下一责任方，不把开发验证写成生产交付批准。

