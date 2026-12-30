# REV 内部产物契约

本文件只定义套件内部 `REV` 记录；面向用户的评审结果结构见 [outline.md](outline.md)。

## 通用信封

正式 `REV` 可沿用 `DEV-SUITE-8.0`；校验器也接受 8.1，专业产物规则相同；7.0 和 7.1 存量产物继续兼容。包含 `protocol_version/id/type/change/version/status/owner/sources/applies_to/risks/evidence/updated_at`，按需提供 `supersedes`。

批准前逐项核实候选、审查范围和证据。引用可用定位字符串或包含项目定位信息的对象。空白、空对象和仅有备注、标签或状态的对象无效。按适用性核实需求和设计来源，项目已有依据可直接引用。

## REV 字段

类型为 `code-review`，ID使用 `REV-*`。该类型名为协议兼容标识，语义上表示对完整实现候选的独立审查，不限于源代码风格检查。至少包含：

- `review_scope`：仓库、文件/模块、包含与排除范围。
- `base`、`head`：不可变提交、摘要或工作区身份。
- `imp_refs`、`build_refs`、`requirement_refs`、`design_refs`、`test_refs`。
- `files_reviewed`、`generated_or_external`、`findings`。
- `required_actions`、`verification_requirements`、`limitations`、`handoff_refs`。
- 8.0 `reviewer`：评审者的 `identity/role/execution_context`。
- 8.0 `implementation_actors`：每个实现责任主体的 `identity/role/execution_context`。
- 8.0 `independence`：`status/basis/compensating_controls`；状态只能是 `Independent`、`CompensatingControls` 或
  `NotEstablished`。

`limitations` 为列表。非阻塞限制可写成文字，结构化限制的 `blocking` 使用布尔值。影响结论的限制明确标记 `blocking: true`。

`Approved` 要求 `review_scope`、`base/head`、`files_reviewed` 和 `evidence` 均有可核实内容，无开放 P0/P1 和阻塞限制。8.x 至少记录一个
实现责任主体；`independence.status` 为 `Independent` 或 `CompensatingControls`。前者要求评审者与所有实现责任主体具有
不同的身份和执行上下文；后者必须记录非空补偿控制。`NotEstablished` 不得批准。

`ChangesRequested`必须包含至少一个开放P0/P1。`Blocked`必须说明阻塞原因和解除条件。外部平台批准必须记录来源、评审人权限、范围、时间和候选身份，不直接等同于体系内完整批准。

## 发现与处置字段

`findings` 中每项必须是对象，具有当前 `REV` 内唯一的非空 `id`、`severity: P0 | P1 | P2` 和
`status: Open | Addressed | AcceptedRisk | Invalid | Superseded`。缺失或未知状态不得视为已处置。

8.x 提交 `ChangesRequested` 或 `Blocked` 时，每项开放 P0/P1 可用 `finding_ref` 定位已有完整发现。直接内嵌时提供位置 `location`、触发条件 `trigger`、影响 `impact`、依据 `evidence` 和最小整改目标 `remediation`。核对原文中的预期与实际差异和验证方法，不另建报告。7.x 存量记录不强制补录这组字段。

- `Addressed/Invalid/Superseded` 必须记录 `resolution.reason` 和非空 `resolution.evidence` 引用列表。
  证据分别说明整改及复查结果、发现不成立的依据或替代关系，不以作者回复直接关闭。
- `Superseded` 还必须提供非空 `superseded_by`，定位后继发现或评审。同一评审内可用发现 ID 或 `REV-001@v1/F-1` 形式，禁止自指或循环替代。批准前核实后继是否存在、处置是否有效，跨评审引用需另行回查。
- `AcceptedRisk` 必须提供以下 `risk_acceptance` 对象；接受风险不等于修复，接受记录及残余风险须随评审交接。

| 字段 | 机器契约 |
| --- | --- |
| `accepted_by` | 非空接受人身份 |
| `authority` | `level` 为 `project-risk-owner` 或 `elevated-risk-owner`；非空 `evidence` 引用列表证明该接受人的项目风险接受权限 |
| `scope` | `base/head` 与当前 `REV` 完全匹配；接受只适用于该发现及这一候选，不能自动扩展到新版本 |
| `reason` | 非空接受理由 |
| `compensating_controls` | 补偿控制字符串列表；没有适用控制时可为空，但保留该字段 |
| `expires_at` | 带时区的有效 ISO-8601 时间，晚于 `REV.updated_at` |
| `invalidates_when` | 非空失效条件列表 |
| `evidence` | 非空风险接受决定证据引用列表 |

P0 的 `AcceptedRisk` 只允许 `elevated-risk-owner`，并必须引用项目更高权限流程的授权与接受决定；普通 reviewer
身份或普通项目风险接受权限不能豁免 P0。P1 接受人可以兼任评审者，但必须另有明确的项目风险接受权限证据，
不能仅凭评审身份自决。上述字段把既有证据、理由、权限、范围和期限要求转为可校验格式，不增加新的发现状态。

7.x 与 8.x 使用相同的发现状态和处置规则；已有记录重新校验时应整理现有处置证据到这些字段，无法补证的内容保持
未确认，不反推历史授权或关闭结论。校验器只检查授权记录的结构完整性，不能认证外部授权真实性、核实证据内容或
证明后继发现已经解决。期限校验以记录的 `updated_at` 为评审时点；消费历史批准时仍需按当前时间、候选和失效条件
重新判断有效性，不自动延长授权。

## 校验

```text
python scripts/validate_review_artifact.py <review.json>
```

校验器只检查最低结构、状态和跨字段不变量，不证明评审充分或发现正确。

## 正式接入

复用正式 `CHG`；没有权威编号时使用 `CHG-PENDING-*`。按 [产物协议](../../dev-orch/references/artifact-contract.md) 管理 `REV`，按 [状态与阶段门](../../dev-orch/references/lifecycle-state-model.md) 区分实现、评审和验证。整改、语义缺口或责任转移使用 [交接协议](../../dev-orch/references/handoff-contract.md)，代码或评审范围变化时按 [失效传播规则](../../dev-orch/references/invalidation-rules.md) 使旧结论失效。
