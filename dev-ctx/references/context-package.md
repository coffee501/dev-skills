# CTX 上下文包

仅用于读取历史记录和完成已采用本协议的在途任务。保留原身份、版本、关联、阻塞和失效判定。新任务直接按[消费方需要](consumer-views.md)引用适用证据，不为兼容而补造制品。

## 旧包最小充分性

消费者先声明当前问题和受影响分支，再判断上下文是否充分：

- `dev-req` 至少需要当前角色入口、可观察结果、现有规则证据和业务语义冲突。
- `dev-dsn` 开展详细设计或 `dev-impl` 实施时，至少需要目标契约或入口、具体符号与数据路径、保持项证据、直接依赖和重要潜在影响。
- 由 `dev-dsn` 自动判断是否需要概要设计。仅在需要架构决策时，补充目标范围的系统边界、运行单元、关键依赖、数据权威证据或候选，以及核心实现路径。
- `dev-test/dev-val` 至少需要可观察行为、关键分支、状态与副作用、失败路径、环境条件和可用观察点。
- 套件外部交付或生产责任流程如需引用上下文，应获得运行单元、环境与配置边界、迁移或开关、外部依赖、观察和恢复入口；`dev-ctx` 只提供已有事实，不承担外部执行。

## 旧包刷新

在途任务比较 `CTX.revision`，保留原编号和历史证据，含义变化时增加版本或创建后继编号。相关 CTXF/CTXP 先标 PotentiallyStale，复核后恢复或标 Stale。按原号复核 CTXG 及解除依据，按下文资格条件重算父包。沿 consumer_refs 或统一索引定位消费者，正式失效通知沿用 Prepared HOF。

仅对旧协议，以下变化会使相关上下文进入 `PotentiallyStale` 或 `Stale`：绑定版本变化；关键实现、契约、配置、生成源、迁移或
部署发生语义变化；运行事实超出记录环境或新鲜度；索引与目标仓库或版本不匹配。上下文失效不自动说明业务需求或
目标设计失效，但引用该上下文的结论必须重新评估。

子制品变化时按 `dev-ctx` 的聚合规则判断父包状态：非关键子制品失效只影响引用分支；关键性未知或关键子制品进入
`PotentiallyStale/Stale` 时，父 `CTX` 先进入 `PotentiallyStale`。失效通知必须使用标准 `Prepared HOF`，并通过
`consumer_refs` 或统一制品索引定位已知消费者；无法证明消费者覆盖完整时保留该未知边界。

## 标识与状态

- `CTX-001`：一定范围和版本的可复用As-Is上下文包。
- `CTXF-001`：单一事实或受控推断。
- `CTXP-001`：从入口到结果的观察实现路径。
- `CTXG-001`：未知、冲突、证据缺口或动态边界。

四类对象都属于正式产物。`CTXF/CTXP/CTXG` 的完整字段见
[context-artifacts.md](context-artifacts.md)，不得只以无版本列表项代替正式子制品。

`CTX` 状态使用：

> `Draft → Ready → PotentiallyStale → Ready / Stale`

> `Ready / PotentiallyStale / Stale → Superseded`

`Ready`只针对声明范围。发现适用版本或来源可能变化但尚未完成语义判断时进入 `PotentiallyStale`；确认不受影响后
回到 `Ready`，确认结论不再适用后进入 `Stale`。任何现存状态被新版本替代时都可进入 `Superseded`，不得覆盖历史。

## CTX 信封

下方展示正式协议字段。`|` 分隔可选值，实际产物按证据选择一个。编号、版本和时间取自实际登记，空集合不代表已检查或已就绪。

```yaml
protocol_version: DEV-SUITE-8.0
id: CTX-001
type: implementation-context
change: none
version: 1
status: Draft | Ready | PotentiallyStale | Stale | Superseded
owner: dev-ctx
sources: []                    # 已检查的来源或上游产物
applies_to:
  repositories: []
  contracts: []
  configurations: []
  environments: []
supersedes: []
purpose: []
scope: []
out_of_scope: []
revision:
  repositories: []            # 位置与版本或快照摘要。使用 Git 时补 commit、branch 和本地改动
  contracts: []               # 名称、版本或摘要
  configurations: []          # 配置集、版本或摘要，不记录密钥值
  generated_sources: []       # 生成源和生成版本
  deployments: []             # 部署清单或运行单元版本
  runtime_observations: []    # 环境、时间窗口和版本
  indexes: []                 # 工具、仓库、目标版本或摘要和索引时间
facts: []                     # { id: CTXF-001, version: 1 }
paths: []                     # { id: CTXP-001, version: 1 }
gaps: []                      # { id: CTXG-001, version: 1 }
risks: []
evidence: []                  # 支撑包级结论的证据定位器
invalidates_when: []
consumer_refs: []             # 或统一制品索引位置
updated_at: YYYY-MM-DDThh:mm:ss+08:00
```

可复用项目基线使用 `change: none`；为特定变更调查时关联对应 `CHG`。`revision`记录每个仓库、契约、配置集和环境
证据的版本或摘要。未知版本必须显式标记，不能用当前时间代替。`sources` 表示调查目录，`evidence` 表示直接支撑
结论的定位器，两者不得混用。

## 临时视图与正式上下文

- 单次回答“当前如何实现”时默认输出临时上下文视图，不分配正式编号、版本或状态，也不作为后续可直接复用的基线。
- 用户要求建立基线、跨两个以上阶段复用、需要失效传播或正式交接时，输出正式 `CTX` 及所需子制品。
- 临时视图升级为正式 `CTX` 时必须重新确认范围、修订、新鲜度、证据和失效条件，不能只补一个编号。

## 可消费资格与聚合规则

下游只消费满足以下条件的 `Eligible CTX`：

1. `CTX.status` 为 `Ready`，且 `applies_to` 与目标范围、版本、配置和环境匹配。
2. 当前消费者最小充分性所需的 `CTXF/CTXP` 均为 `Ready + Current`。
3. 不存在 `blocking_for` 命中当前消费者及分支的开放 `CTXG`。
4. 关键动态边界、仓外依赖、未覆盖范围和失效条件已经记录。

非关键子制品过期只影响引用它的消费者分支，不自动使整个包失效。关键子制品进入 `PotentiallyStale/Stale`，或无法
确定其关键性时，父 `CTX` 进入 `PotentiallyStale`，完成语义评估后再恢复 `Ready` 或进入 `Stale`。

## 最小内容

根据消费者需要选择，不强制生成空章节：

1. 范围、版本、目的、来源和新鲜度。
2. 仓库、模块、构建单元与运行单元。
3. 入口、契约、数据、事件、任务、配置、外部依赖和部署表面。
4. 关键 `CTXP` 及状态、数据、副作用和失败路径。
5. `CTXF` 事实索引及证据。
6. `CTXG` 未知、冲突、仓外和动态边界。
7. 对目标消费者的可依赖内容与禁止推断内容。

图不是必选产物。只有系统边界、依赖网络或执行顺序无法用简短表格清楚表达时才生成对应图。

## 生命周期与就绪

按 [产物协议](../../dev-orch/references/artifact-contract.md) 输出 `CTX/CTXF/CTXP/CTXG`。发生正式责任转移、上下文缺口阻塞、
仓外证据请求或失效通知时，按 [交接协议](../../dev-orch/references/handoff-contract.md) 起草 `Prepared HOF`。代码、契约、配置、
数据模型、部署或运行证据变化时，按 [失效传播规则](../../dev-orch/references/invalidation-rules.md) 重新评估上下文新鲜度。

共享协议不可用时仍可完成定向理解、项目基线、增量刷新和上下文评审，使用本地临时标识并保留范围、版本、来源、
适用对象、风险、证据和时间；不得宣称正式 `Eligible CTX`、全局编号或标准HOF已经确认。

## 判断上下文就绪

`Ready` 只表示声明范围内具备足够、可追溯且当前有效的实现上下文，不表示理解了整个系统。正式上下文必须按
[上下文包规则](context-package.md) 同时满足 `Ready`、适用范围匹配、消费者最小充分性、所需子制品
`Ready + Current` 且不存在命中当前分支的开放阻塞 `CTXG`，才能称为 `Eligible CTX`。否则保持 `Draft` 或相应失效
状态，但仍可交付已确认部分。
