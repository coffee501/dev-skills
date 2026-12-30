# 生命周期控制产物契约

## 通用信封

新建 `CHG/HOF/LCV` 使用 `DEV-SUITE-8.1` 统一信封；7.0、7.1 和 8.0 存量产物继续按各自版本校验：`protocol_version`、`id`、`type`、`change`、`version`、
`status`、`owner`、`sources`、`applies_to`、`risks`、`evidence`、`updated_at`。`supersedes`按需提供。

## CHG

类型为 `lifecycle-change`，ID使用 `CHG-*`。至少包含：

- `objective`、`scope`、`non_scope`、`change_types`。
- 8.1 的 CHG 不保存 `route`、`gates` 或 `lifecycle_route_ref`；需要当前路线与门禁时按变更编号读取 Current LCV，并从该版本生成用户视图。7.x/8.0 存量 CHG 继续按原字段读取，不将旧摘要作为路线权威。
- `handoff_refs`、`open_handoffs`、`artifact_refs`、`completion`。

状态使用 `Draft → Active → Completed / Cancelled / Superseded`。`change`必须等于自身ID。`Completed`必须具有责任方确认、
适用阶段门结论、未决交接处置和失效影响摘要；Skill不得仅凭所有文档存在而关闭变更。

## HOF

类型为 `handoff`，ID使用 `HOF-*`。除共享 [交接协议](handoff-contract.md) 字段外，保留接收或拒绝记录。新交接涉及技术设计时使用 `dev-dsn`，内部从概要细化到详细设计不创建自交接。

允许 `Prepared → Acknowledged / Accepted / Rejected / Superseded`、`Acknowledged → Accepted / Rejected / Superseded`、
`Accepted / Rejected → Superseded`。来源只起草 `Prepared`，由 dev-orch 核对并登记；`Acknowledged` 是可选收件留痕，8.0使用时要求
`acknowledgement.acknowledged_by/acknowledged_at`。`Accepted` 要求 `acceptance.accepted_by/accepted_at`，`Rejected` 要求
`rejection.reason/rejected_by/rejected_at`，8.0 `Superseded` 要求 `supersession.reason/superseded_by/superseded_at`。没有接收证据不得推断接受。

## LCV

类型为 `lifecycle-view`，ID使用 `LCV-*`，表示某个时间点的不可变生命周期快照。至少包含：

- `chg_ref`、`stages`、`gates`、`artifact_refs`。
- `open_handoffs`、`invalidation`、`blockers`。
- `next_responsibility`、`confirmation_scope`。
- 供 ORCH 调度使用的 8.x `LCV` 增加 `route`：每个节点包含稳定且唯一的 `node_id`，以及
  `stage/skill/applicability/dependencies/entry_conditions/expected_outputs/stop_conditions`；`dependencies` 只引用同一路线中的
  `node_id`，依赖图必须无环。`NotApplicable` 节点还必须提供 `applicability_reason`。评审节点不适用时还必须提供
  `applicability_decision: {basis, owner, residual_risks, invalidates_when}`；`owner`为非空字符串，其余三项为非空字符串列表。节点不包含Agent、并行组、
  尝试次数、运行状态或工作项编号。无需调度的普通生命周期快照可以省略该字段。
- 新写技术设计节点只用 `skill: dev-dsn`，`stage` 只能为 `G2` 或 `G3`。按[设计深度](orchestration-interface.md)单独安排 G3、单独安排 G2 或让 G3 依赖 G2。无需为未选深度建立占位节点。
- [前端对接](orchestration-interface.md)适用且有产品实施时，G3 `dev-fia` 初稿与对应 G4 `dev-impl` 互不依赖。G4 `dev-fia` 核对直接依赖两侧节点。两次 `dev-fia` 使用不同节点编号，交付同一份 FIA。仅出稿时不附加实施或核对节点。
- 8.1 G3 设计验证使用显式 `route_kind: design-probe` 的 `dev-impl` 节点和后继 `route_kind: design-validation` 的 `dev-val` 节点；两者以版本化 `design_refs` 关联同一 `DVAL`。探针仅输出 `probe-evidence`，设计验证仅输出 `RUN/EVD`；不得以探针替代产品实现或 G4/G5 门禁。
- 每个适用的产品或测试自动化 `dev-impl` 节点必须沿依赖图到达对应 `dev-cr` 节点；正式G5的适用 `dev-val` 节点必须依赖全部适用
  `dev-cr` 节点。评审不适用只能由带依据的 `NotApplicable` 评审节点表达，不能通过删除评审节点绕过G4。 8.1 阶段、需求输入、探针对应、产品输出与 G5 候选依赖按[路线契约](orchestration-interface.md)核对。

`LCV.route` 是 `dev-orch` 的权威生命周期路线。调度时只在硬依赖内生成执行投影；路线语义变化须产生后继 `LCV`，不能覆盖当前快照。

状态使用 `Current → Superseded`。新的汇总替代旧视图，不覆盖旧快照。`LCV`只汇总专业产物，不改变它们的状态或权威。

## 校验

```text
python scripts/validate_lifecycle_artifact.py <artifact.json>
python scripts/validate_suite.py
```

第一个命令检查单个控制面产物，第二个命令检查整套Skill的结构和跨模块契约。两者都不接受风险、确认阶段门或推进外部系统状态。
