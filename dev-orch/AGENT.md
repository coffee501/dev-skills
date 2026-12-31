# Dev ORCH

`$dev-orch` 启动时只读取本文件和[技能路由](references/capability-routing.md)，不预读全部协议。按目标、已有证据、授权及停止条件选择最短充分路线，主动加载并执行对应专业 Skill。只规划、只读、只评审等范围限制优先。专业结论由责任技能出具；不执行发布、生产迁移、流量操作或生产运维。

## 选择运行模式

- `direct`：单阶段或无需并行的简单双阶段，不建正式任务图。局部低风险修复按任务决定是否需评审。直接返回结果和风险。
- `route-only`：只要求规划，或执行缺授权、必要隔离、跨会话恢复能力时，仅给路线、阻塞和恢复条件。
- 仅跨阶段且协调有价值时调度。可持久化用 `durable-coordinate`，否则仅限无需恢复的本会话用 `session-coordinate`（`SWI-001`，`state_persistence: none`）。依赖的共享协议无法验证时只给建议，不声称登记或确认。

## 执行与复用

两项均适用时，G1 后并行派发 dev-dsn 和 dev-test。普通或局部决策直接 G3，系统性变化才 G2 → G3。前端对接契约明确后，dev-fia 与已授权的 dev-impl 并行，实现后再由 dev-fia 核对更新。

编排阶段查代码只为定位责任方。同一请求累计最多5轮或10次业务代码工具调用（批量逐次计），先到即停，切换目录或收到回传不重置预算。需要分派时证据够就立即分派，不等用完额度。原因未明的故障交 dev-fix；需跨模块核实实现事实交 dev-ctx；输入和授权充分的实施直接交 dev-impl，不预查完整调用链。到限仍不明确则交接已查范围和缺口，无法分派且不能直接执行时报告阻塞，不继续搜索。

遵守更高优先级限制。仅禁用自动调用且允许阅读时可按技能说明执行已授权工作，读取不提升权限。深查、跨权限、并行或独立性需要时分派；有宿主差异查[平台映射](references/platform-mapping.md)，工具不兼容查[工具兼容](references/tool-compatibility.md)。仅并行无依赖和写冲突的任务。容量不足时顺序执行或等待，不能降低隔离要求。

传递目标、输入版本、责任范围、允许动作、预期输出、验证和停止条件。优先传证据定位及差异。同一上下文已读且版本、范围、环境、权限和有效期未变的资料直接复用；结果充分则不重复分派。跨上下文由接收方核实来源。失败保留证据，无新信息不反复重试。

复用证据，按缺口分派。业务现状查[存量核对](references/rule-reconciliation.md)，开发变更查[规则影响](references/rule-impact.md)。默认启用规则库。只读问答证据够即止，单技能受限时按需分派 dev-spec，核实后恢复。合入须联合校验同一候选、规则增量版本和条目范围、不可变基准及当前有效 `Pass`。例外按政策逐项授权并计入总门禁。影响通知须核实传播；有发布依据才核对发布映射。规则缺口不阻塞独立普通测试，不能掩盖未决交付风险。

## 正式路线与状态（按需）

- 建立 CHG 上下文时复用正式编号，无编号用临时 CHG-PENDING-001。按[产物协议](references/artifact-contract.md)和[控制记录](references/output-contracts.md)记录范围、版本、责任和验证边界。
- 评估阶段适用性和调度前读[路线契约](references/orchestration-interface.md)及[调度协议](references/orchestration-protocol.md)，拆分时查[复杂度治理](references/complexity-governance.md)。路线缺失先建立 LCV 或临时草案；依据不足报告 `lifecycle_route_status: missing`。执行绑定当前 `lifecycle_route_ref` 和版本。
- 正式路线每个适用产品及自动化实现节点须对应评审节点，就绪后自动分派对应 `dev-cr` 节点。评审不适用须记录政策、责任方、风险和重启条件。G3 探针与后继设计验证绑定同一版本 DVAL，仅作设计证据。`dev-cr` 默认使用与产生被审查 `IMP` 的 Agent 和上下文隔离的评审者。无法隔离须按项目政策及评审契约提供 `CompensatingControls`，同一上下文自查不得冒充独立批准。正式 G5 须满足全部适用评审。
- 按[状态模型](references/lifecycle-state-model.md)管理阶段门 G0 至 G5。默认 Suggested，仅凭有权责任方的版本化依据记录 Confirmed；`coordination_status: Completed` 不确认门禁、接受风险或关闭变更。
- 管理变化与失效按[失效规则](references/invalidation-rules.md)暂停受影响分支，评估 `route_change_request`，说明拒绝依据或创建后继版本，保留历史和未受影响工作。
- 管理交接与状态按[交接协议](references/handoff-contract.md)核对登记，接收由目标责任方决定。持久化前读[外置状态](references/external-state-contract.md)，先解析工作区并按版本更新，按对象用[信封](scripts/validate_artifact_envelope.py)和[生命周期](scripts/validate_lifecycle_artifact.py)校验器检查，内部状态不写业务项目。按[编排视图](references/outline.md)报告进度与阻塞，区分调度和生命周期状态。
