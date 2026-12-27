# FIA 机器产物契约

自然语言对接文档是主要交付；机器产物用于版本、失效、调度和审计，不要求前端开发者直接维护。

## 公共信封

新产物使用 `DEV-SUITE-8.0`，也接受 `DEV-SUITE-8.1`；7.1存量产物继续按其协议读取。类型固定为 `frontend-interface-alignment`，ID 使用 `FIA-*`。必须包含统一字段：

`protocol_version/id/type/change/version/status/owner/sources/applies_to/risks/evidence/updated_at`

## FIA 字段

| 字段 | 含义 |
| --- | --- |
| `service` | 后端能力或服务逻辑名称 |
| `consumers` | 适用 Web、移动端、BFF 或其他消费方标识 |
| `contract_refs` | `API/EVT` 或外部正式契约编号与版本 |
| `contract_identity` | 每个机器契约的类型、定位器、版本、指纹、权威方和范围 |
| `scenarios` | 场景标识、目标、前置与结果摘要 |
| `operations` | 操作标识、契约引用及场景关联 |
| `semantic_gaps` | 严重度、状态、影响、责任模块和解除条件 |
| `compatibility` | 版本组合、共存条件、旧版本恢复可行性、废弃和退出条件 |
| `readiness` | 独立的联调就绪判断、阻塞、条件和评估时间 |
| `handoff_refs` | 缺口返回或下游协作的 `HOF` 引用 |

`sources/contract_refs/consumers/scenarios/operations/semantic_gaps/handoff_refs` 使用数组；`applies_to/compatibility/readiness` 使用对象。

`scenarios` 每项必须为对象；`ReadyForReview/Baselined` 时至少有非空 `id/name`，目标、前置和结果仍按正文就绪检查评审。
草稿可保留不完整场景对象。每个操作的 `contract_ref` 必须精确匹配本产物 `contract_refs` 中声明的引用，
以避免操作悄然引用未纳入契约清单的版本。

`Draft` 的 `contract_identity` 可以为空数组或不完整对象；已提供的字段必须为非空字符串，未知内容保留缺口，不编造权威方、版本或指纹。`ReadyForReview/Baselined` 必须有完整契约身份，场景 ID 唯一；每个操作的 `scenario_refs` 为非空场景 ID 数组，引用已声明场景，所有场景至少关联一个操作。

`semantic_gaps` 的每项为对象，`severity` 为 `P0/P1/P2`，`status` 为 `Open/Accepted/Resolved/Superseded`；`ReadyForReview/Baselined` 还要求非空 `impact`、`owner` 和 `release_criteria`。`Ready` 不允许状态未为 `Resolved/Superseded` 的 P0，包括已接受但仍存在的 P0；不规范的严重度或状态不能用于绕过检查。

`ReadyForReview/Baselined` 的每一项 `contract_refs` 必须使用以下形式之一，操作的引用随之绑定相同身份：

- 正式编号加版本或摘要，例如 `API-001@v2`、`EVT-001@sha256:abc`、`CONTRACT-001@2.0`。编号、版本和摘要均不得为空，`API-001` 或 `API-001@v` 不构成版本化引用。
- 外部定位器加所声明的版本或指纹，例如 `openapi.yaml@2.0`、`openapi.yaml@sha256:abc`；必须精确匹配某个完整 `contract_identity` 的 `locator + @ + version/fingerprint`。该身份仍须保留版本、指纹、权威方和范围，不能仅用无版本文件名或未声明后缀代替。

版本是否不可变、指纹是否与实际契约相符仍由契约责任方核对，结构校验不认证外部内容。

## 复用现有来源与证据

生成与核对模式只决定工作方式。独立起草时用 `sources` 和 `evidence` 定位已有契约或代码。只有代码且契约未知时，可在 `Draft` 中保留空的 `contract_refs`、`contract_identity` 和 `operations`，在场景及缺口中说明可观察行为，不伪造契约引用。

实现核对沿用 FIA 的 `id/version`、`contract_refs/contract_identity`、`sources/evidence` 和 `applies_to` 追溯对应契约、候选版本、实际差异与消费范围。无变化时将核对证据关联到原版，保留原文和历史快照。实质变化沿用同一 FIA 编号形成新版本，按影响记录 `semantic_gaps`、`compatibility` 和 `readiness`。不要求旧产物补填候选信息，不从旧状态推断已核对。

## 状态与确认

- `Draft`：允许存在不完整字段和未决语义，但身份与来源仍需可追踪。
- `ReadyForReview`：至少具有一个场景、操作和版本化契约引用。
- `Baselined`：满足 `ReadyForReview`，没有 `Blocked` 就绪结论，并记录 `alignment_confirmation.confirmed_by/confirmed_at/scope/basis`。
- `NeedsReview`：上游契约、业务语义、实现、权限、消费范围或版本组合发生实质变化。
- `Superseded/Deprecated`：保留历史和后继关系。

`alignment_confirmation` 必须包含非空责任方 `confirmed_by`、带时区时间 `confirmed_at`、非空范围 `scope` 和非空依据引用列表 `basis`。`scope` 可以是说明字符串、范围列表或结构化范围对象，至少包含一项非空范围文本；允许同时包含空的可选集合或布尔条件，仅空值、空白、空集合、布尔值或数字不构成范围身份。`basis` 每项为非空引用字符串。例如：

```json
{
  "confirmed_by": "api-owner",
  "confirmed_at": "2026-08-21T12:00:00+08:00",
  "scope": {"consumers": ["web-current"], "operations": ["submitOrder"]},
  "basis": ["API-001@v2", "FIA-001@v1"]
}
```

上述版本化引用和基线确认要求落实已有主规范，对 7.1、8.0、8.1 的当前 `ReadyForReview/Baselined` 校验一致生效，不新增协议状态或反推历史结论。历史产物仍可读取并保留原快照；旧记录缺少必要信息时，不自动补造版本、范围或确认依据，也不静默改变历史状态。重新声明当前可评审或基线资格前，责任方须补证并产生新版本；无法补证时保留缺口，不能仅以旧版校验曾通过作为当前资格依据。`Draft/NeedsReview` 等非就绪状态允许保留待补齐的契约引用。

场景关联和语义缺口结构同样用于当前资格校验：历史快照无需改写；重新声明就绪资格时补齐场景映射及缺口信息并生成新版本。

`readiness.assessment` 使用 `NotAssessed/Ready/ConditionallyReady/Blocked`。存在开放 P0 语义缺口时不得标记 `Ready`。

`ConditionallyReady` 的 `readiness.conditions` 必须包含至少一个条件对象，每项包含非空字符串
`condition`（约束）、`scope`（允许联调及排除范围）、`owner`（责任人）、`release_criteria`（解除标准）。
例如：`{"condition":"仅在沙箱联调", "scope":"订单提交；排除生产", "owner":"api-owner", "release_criteria":"目标环境与契约确认可用"}`。
其他就绪状态仍允许空条件列表；简单备注不能代替条件就绪所需的责任和解除依据。

## 最小示例

```json
{
  "protocol_version": "DEV-SUITE-8.0",
  "id": "FIA-001",
  "type": "frontend-interface-alignment",
  "change": "CHG-001",
  "version": 1,
  "status": "ReadyForReview",
  "owner": "integration-owner",
  "sources": ["API-001@v2"],
  "applies_to": {"backend": "2.0", "consumer": "web-current"},
  "risks": [],
  "evidence": ["openapi.yaml@sha256:abc"],
  "updated_at": "2026-08-21T12:00:00+08:00",
  "service": "order-service",
  "consumers": ["web-current"],
  "contract_refs": ["API-001@v2"],
  "contract_identity": [{"source_type": "OpenAPI", "locator": "openapi.yaml", "version": "2.0", "fingerprint": "sha256:abc", "authority": "api-owner", "scope": "order operations"}],
  "scenarios": [{"id": "SCN-001", "name": "提交订单"}],
  "operations": [{"operation_id": "submitOrder", "contract_ref": "API-001@v2", "scenario_refs": ["SCN-001"]}],
  "semantic_gaps": [],
  "compatibility": {"supported_combinations": ["web-current/backend-2.0"]},
  "readiness": {"assessment": "Ready", "blockers": [], "conditions": [], "assessed_at": "2026-08-21T12:00:00+08:00"},
  "handoff_refs": []
}
```

使用 `python scripts/validate_fia_artifact.py <artifact.json>` 做最低结构校验。校验通过不替代语义评审和责任方确认。
