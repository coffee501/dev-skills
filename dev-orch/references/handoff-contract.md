# Dev 体系交接协议

## 使用原则

跨 Skill 传递正式工作时创建 `HOF`。普通引用不需要交接包；发生责任转移、阶段推进、阻塞返回或失效通知时必须使用。

同一候选、同一验证范围和责任转移只需一份验证交接。dev-impl 提供实现及构建引用，dev-cr 在批准后补入评审结论、剩余风险和验证要求并起草，dev-orch 核对已有 HOF 后登记，不重复登记或重新唤起实现者抄写。评审不适用时由实现方附政策依据。独立责任转移单独记录，输入变化留存旧版并重新评估。摘要从原记录投影，不另建同内容文件。

## 标准交接包

| 字段 | 要求 |
| --- | --- |
| `protocol_version` | 当前 Dev 体系协议版本 |
| `id` | 稳定 `HOF-001`；无权威登记时使用临时编号 |
| `type` | 固定为 `handoff` |
| `change` | 关联 `CHG`；独立 `change: none` 上下文基线的缺口、仓外证据或失效通知允许为 `none` |
| `version` | 不可变交接版本；状态转换增加版本，输入或交接内容变化时创建后继编号并替代旧交接 |
| `status` | `Prepared/Acknowledged/Accepted/Rejected/Superseded` |
| `from` / `to` | 来源和目标 Skill 或正式责任流程 |
| `reason` | 阶段推进、问题返回、责任转移、重新评审、失效通知、执行失败或运行反馈 |
| `inputs` | 产物编号、版本和适用范围 |
| `preserved_behavior` | 下游不得改变的规则、契约和结果 |
| `decisions` | 已接受决策及确认依据 |
| `unresolved` | P0/P1/P2、责任方、影响和解除条件 |
| `invalidated` | 已失效或需要复审的下游产物和证据 |
| `expected_outputs` | 目标流程需要交付的产物类型 |
| `entry_conditions` | 目标流程开始前必须满足的条件 |
| `owner` | 交接和接收责任角色 |
| `sources` | 触发交接的上游产物编号及版本 |
| `applies_to` | 交接适用的代码、契约、数据、环境或交付候选版本 |
| `supersedes` | 被替代交接及版本；没有则省略 |
| `risks` | 未决风险、接受信息和失效条件 |
| `evidence` | 支撑交接原因、失效或阻塞结论的证据 |
| `updated_at` | 明确时间和时区 |

## 交接状态

允许以下转换：`Prepared → Acknowledged / Accepted / Rejected / Superseded`；
`Acknowledged → Accepted / Rejected / Superseded`；`Accepted / Rejected → Superseded`。

- 来源 Skill 起草 `Prepared HOF`，提供输入版本、范围、证据和目标责任方。由 `dev-orch` 登记正式交接前核对这些内容，登记后仅依据目标责任方或其正式责任系统的决定记录接收或拒绝。
- 独立调用、无登记权限或状态服务不可用时，保留临时编号和 `Prepared` 内容，注明未登记。恢复后先查重再登记，保留临时编号与正式编号的对应关系。
- `Acknowledged` 是可选的收件留痕，不是接受前置门。若使用，8.0必须保留
  `acknowledgement.acknowledged_by/acknowledged_at`；知悉不等于接受。
- 发现目标流程、输入版本或责任方不正确时标记 `Rejected` 并说明理由。
- `Accepted` 或 `Rejected` 本身构成目标责任方的决策记录；尚无这类记录时不得推断已接受。
- 新交接替代旧交接时保留旧编号和后继关系；8.0 `Superseded` 同时保留 `supersession.reason/superseded_by/superseded_at`。
- 独立项目上下文基线使用 `change: none` 时，可以直接产生 `change: none` 的上下文交接；不得为了满足格式虚构 `CHG`。

## 严重度和优先级

- P0/P1/P2表示来源侧问题严重度。
- 目标流程单独判断处理优先级和影响。
- P0只阻塞受影响分支；其他有可靠输入的工作可以继续。
- 风险接受必须记录权限、依据、范围、到期时间和失效条件。

## 交接路由

| 问题 | 目标流程 |
| --- | --- |
| 当前实现、调用链、业务流程或技术上下文未知 | `dev-ctx` |
| 业务目标、规则、状态、数据语义、验收 | `dev-req` |
| 系统边界、职责、数据权威、总体一致性 | `dev-hld` |
| 字段、接口、事务、错误码、实现机制 | `dev-lld` |
| 前端消费场景、调用顺序、字段使用、错误处理、联调与版本协作说明 | `dev-fia` |
| 代码、配置、迁移或自动化实现 | `dev-impl` |
| 独立实现审查、评审结论和整改复审 | `dev-cr` |
| 测试覆盖、用例、数据和预期 | `dev-test` |
| 执行、证据、失败分类和质量门禁 | `dev-val` |

发布、生产迁移、流量操作、生产恢复、事故治理、合规、SLO、安全授权、外部供应方或项目审批问题路由套件外部正式责任流程，不强行塞入错误的 `dev-*` 模块，也不创建8.0已移除的发布或运行产物。

`dev-fia` 发现业务、架构或接口语义缺口时必须返回实际权威模块，不能在对接文档中自行修订；只缺少消费侧组织、
样例、版本组合或联调说明时才由 `dev-fia` 负责。
