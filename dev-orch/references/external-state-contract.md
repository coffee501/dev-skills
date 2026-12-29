# 外置状态契约

本契约定义 Dev Skills 如何保存生命周期中间状态。`dev-state` 负责控制状态持久化，以及版本、状态转换、路线结构和跨对象的机械一致性；专业内容结论、调度决策和责任方授权仍分别由专业 Skill、`dev-orch` 和有权限责任方承担。状态服务不授权向项目写入任何文件。

## 存储边界

以下内容只能进入项目外部状态库：

- `dev-orch` 管理的 `CHG/HOF/LCV` 及其历史版本。
- ORCH拥有的 `WIT` 及其尝试和运行状态。
- Agent 运行身份、任务认领、尝试次数和阻塞原因。
- 尚未确认的需求、设计、测试和验证草稿信封。
- 失效记录、临时验证结果、日志摘要和证据引用。
- Promotion 准备和确认记录。

语义所有权不因存储位置改变：`CHG/HOF/LCV/WIT` 由 `dev-orch` 按共享协议管理。专业产物及结论归对应 Skill；交接接受、风险接受、阶段门确认和变更关闭必须具有相应责任方的明确证据。

状态根目录按以下优先级解析：

1. `DEV_SKILLS_STATE_HOME`。
2. `${CLAUDE_PLUGIN_DATA}/dev-state`。
3. 操作系统用户状态目录。

不得回退到项目目录、插件安装目录或系统临时目录。插件安装目录会随版本更新而变化，只能读取服务代码。

创建状态目录或数据库前，路径边界检查解析最近已存在祖先的真实位置，再拼接尚不存在的路径段；符号链接或 Windows junction 指向项目时，即使末级状态目录尚不存在也必须拒绝。无法解析的链接按失败处理，不通过创建其目标继续执行。

SQLite 可写资源集合为 `dev-state.db`、`dev-state.db-wal`、`dev-state.db-shm` 和 `dev-state.db-journal`。即使当前 WAL 模式未使用某个辅助文件，仍对完整集合执行同一策略：不存在的文件可由 SQLite 创建；现存文件必须为普通文件、文件末级不得为符号链接（包括悬空链接），且硬链接计数必须为 1。不得通过主文件或辅助文件的别名写入其他位置。

启动时在创建目录、打开 SQLite 或执行迁移前，以及 `workspace_resolve` 的写事务前，复用上述完整资源检查；即使尚无项目路径，也拒绝文件别名或非普通文件。已知项目路径时，同时核对状态目录及资源路径的真实位置；启动时未知项目路径不代表已证明状态位于项目外，须在 `workspace_resolve` 得到项目路径后补足核对。合法的外部目录 junction 和普通外部数据库仍可使用、重开；拒绝资源时不得修改其目标或创建数据库辅助文件。

状态目录应为受信任的本地目录。上述预检拒绝检查时已存在的不安全资源，不保证抵御具有该目录写权限的其他进程在检查后并发替换文件或链接；该部署前提不能由路径检查或单元测试代替。

## 工作区身份

`workspace_resolve` 使用项目规范路径与可用的 Git common directory 建立外部绑定，返回 `WS-*`。同一 Git 仓库的 worktree 共享工作区；项目移动时可通过显式 `workspace_id` 绑定新路径。Remote 指纹仅用于辅助识别，不单独决定身份。

解析时在同一事务中读取项目路径、common directory 和显式 `workspace_id` 的已有绑定，统一核对后再写入。已有身份一致时补齐所有缺失的路径别名；先按项目路径建立工作区、后补 common directory 时保留原工作区编号。任何已有绑定指向不同工作区时返回 `CONFLICT`，不得忽略其中一条、自动合并或重绑到另一身份；显式指定的 `workspace_id` 不存在时返回 `NOT_FOUND`，不得回退到其他已有绑定或创建新身份。失败事务不留下部分别名更新。

所有状态引用使用：

```text
devstate://workspace/{workspace_id}/change/{change_id}/{object_type}/{object_id}@v{version}
```

## 生命周期对象操作

- `change_get`、`lifecycle_get`、`handoff_get/handoff_list` 是不创建、不推进对象的控制面读取接口，供路线评估与恢复使用。
- `change_get_or_create` 只复用或创建 `CHG`；后续使用 `change_put` 按 `Draft → Active → Completed/Cancelled/Superseded` 推进，并保留乐观版本控制。终态不得重新打开；归档只附加归档记录，不把状态改成协议外的 `Archived`。
- `lifecycle_put` 必须使用正式 `LCV-*` 作为 `lifecycle_id`，只接受 `Current/Superseded`。创建后不得原地改写内容；产生后继视图时，以新 `lifecycle_id`、旧ID和旧版本在同一事务中把旧视图置为 `Superseded` 并创建新的 `Current`。输入失效时也只能将旧视图标记为 `Superseded`，不得写入 `Active/NeedsReview` 等其他对象的状态。
- `handoff_prepare` 必须保存标准交接包的协议版本、原因、输入、保留行为、决策、未决项、失效项、期望输出和进入条件；来源与目标必须不同。`protocol_version` 支持 `DEV-SUITE-7.0/7.1/8.0/8.1`，兼容未传该参数的旧调用并默认保存 `DEV-SUITE-8.1`。同一变更内的 HOF 编号只能首次创建；已有对象无论处于何种状态均不得重新准备或覆盖决定，内容变化须创建后继编号并按交接协议替代旧对象。
- `handoff_acknowledge` 是目标责任方可选的收件留痕，不是接受或拒绝的前置条件；目标责任方可从 `Prepared` 或
  `Acknowledged` 直接调用 `handoff_accept/handoff_reject`，分别保存责任人、时间与证据。后继交接使用
  `handoff_supersede`，不得把接受与拒绝共用一个含糊的决定字段。
- `invalidation_apply` 对 HOF 只允许从非 `Superseded` 状态进入 `Superseded`，保留原决定并记录执行责任人、时间、原因与失效记录版本。不得通过失效接口重新准备、确认收件、接受或拒绝交接；任一目标不合法时整个失效批次回滚。
- `invalidation_apply` 对 CHG 复用 `change_put` 的状态转换约束，终态不得重新打开；对 LCV 只允许 `Current → Superseded`，不得恢复旧路线。失效接口不得改变 WIT、Agent Run、Promotion 或失效记录自身的状态；先使用工作项操作完成停止及运行收尾，再登记相关产物和路线的失效。
- 专业产物通过失效接口只能进入 `PotentiallyAffected/PotentiallyStale/Stale/NeedsReview/Expired/Revoked/Superseded/Blocked` 等明确的复审、失效或阻塞状态，不得借此获得 `Ready/Approved/Pass` 等正向结论。具体状态是否适用于目标产物，仍由对应专业 Skill 校验；失效登记不能替代专业确认。

正式写入的控制对象在 `payload.protocol_version` 中声明协议版本。状态服务在写入 8.1 CHG 时拒绝 LCV 专属字段，在写入带路线的 8.x LCV 时检查节点结构、依赖图及 G3/G4/G5 约束；设计探针只允许 8.1。带阶段字段的路线缺少协议版本时拒绝写入。存量简化载荷仍可按原边界读取。完整信封和专业内容校验由对应校验器与 Skill 负责，责任方确认不由状态服务推断。

8.x 正式路线的专业节点限定为 `dev-ctx/dev-fix/dev-req/dev-dsn/dev-fia/dev-impl/dev-cr/dev-test/dev-val`，阶段限定为 `G0` 至 `G5`。正式诊断 `dev-fix` 位于 G0。`dev-orch` 是控制入口，`dev-spec` 在正式路线外执行。`dev-ctx` 可承担 G0 上下文核实。仅需业务导览、功能现状说明或局部问答时用 `direct`，无需建立正式状态。

G3 分册从 `dependencies` 读取适用的直接设计上游。每个独立模块用稳定且不同的 `node_id`。例如 G2 声明 `expected_outputs: ["DEC","MOD-order"]`，完成时提供 `outputs: ["DEC-core@v2","MOD-order@v1"]`，每个依赖它的 G3 在 `input_versions` 精确引用这两个版本。公共约定可用上游 G3 的 `DATA/API` 引用。按实际共享范围拆分节点，避免无关模块互相等待。

状态服务在认领、绑定运行和成功收尾时，按工作区、变更、节点取最近一次成功快照，核对依赖指纹和逐级设计输入。G2、G3 标记完成时，路线声明的设计类型或具体编号必须有对应输出，少交或同号多版返回 `INVALID_ARGUMENT`。每个输出的设计编号只能带一个正整数版本。若已登记制品，还要符合当前类型、版本和有效性。缺少、混用或过期返回 `STALE_INPUT`，可按阻塞或取消收尾。无类型声明且无版本输出的历史节点只校验完成和路线范围。`Completed` 不能代替正文评审或 G2/G3 确认。未声明设计依赖的直接 G3 独立执行。

新写技术设计节点只用 `dev-dsn`，必须显式指定 `G2` 或 `G3`。两者可各自独立出现，是否先做 G2 按[设计深度与路线](orchestration-interface.md)决定。写入 8.x 正式路线时，拒绝适用的 G1 `dev-test` 与 `dev-dsn` 之间任一方向的直接或间接依赖。后续测试细化可以依赖技术契约。状态服务不推断设计深度。新写路线、工作项、控制对象责任方和交接端点不得使用[原设计技能名](artifact-contract.md)，旧协议或简化载荷也不能绕过当前能力范围。

8.x 正式路线中的 `dev-fia` 只用 G3 初稿或 G4 核对。适用的初稿与产品实施同时存在时，拒绝缺少核对、核对输入不全或对应出稿与实施串行的路线。具体关联规则见[前端对接与实现](orchestration-interface.md)。

Python 校验器仍按 7.x 解释历史记录。旧快照与审计按原身份可读，读取不触发迁移，也不赋予执行资格。需要继续时由 `dev-orch` 保留旧引用，依据当前设计判断建立后继路线，并核对受影响的工作项与依赖闭包。

## WIT 工作项

工作项至少包含：

| 字段 | 说明 |
| --- | --- |
| `work_item_id` | 稳定 `WIT-*` 编号 |
| `skill` | 唯一目标专业 Skill |
| `input_versions` | 版本化输入引用 |
| `lifecycle_route_ref` / `route_version` / `node_id` | 创建工作项时的 LCV 来源版本和节点，保留供追踪 |
| `route_fingerprint` | 当前节点及其依赖闭包的内容指纹；关联路线内容变化时阻止认领或成功完成 |
| `input_fingerprint` | 按输入版本数组顺序生成的内容指纹 |
| `owned_paths` | 允许修改的项目路径；为空表示不授权写项目 |
| `owned_artifacts` | 责任产物编号 |
| `attempt` | 实际认领次数 |
| `agent_id` | 当前执行 Agent；未认领时为空 |
| `status` | `Prepared/Running/Completed/Blocked/Failed/Cancelled` |
| `expected_outputs` | 预期产物和证据 |

`work_prepare` 只创建新 `WIT`；已有编号不得重置为 `Prepared`、清空尝试次数或丢弃结果。正式调度时须绑定当前 `LCV.route` 中存在且 Skill 匹配的节点。`work_claim` 和成功完成 `work_complete` 前核对当前节点及其依赖闭包的指纹；仅修改 LCV 摘要或无关节点不使工作项失效，关联节点、依赖或 Skill 变化时不得进入 `Completed`。旧版无路线指纹的工作项沿用严格版本核对，必要时重新规划；失效任务按阻塞或取消路径保留证据。重试 `Blocked` 工作项沿用有效的输入和路线绑定；终态工作需要新编号与追踪关系。

创建、认领、绑定 Agent Run 和成功完成前，同时核对当前节点及依赖闭包的 Skill 和阶段仍属于当前能力范围。存量路线中的已删除组件不得通过旧 WIT 恢复执行，也不得通过当前节点间接依赖旧组件；需要先建立有效后继路线。历史任务仍可读取，并通过 `Blocked/Failed/Cancelled` 等收尾路径保留结果和证据。

目标节点明确为 `NotApplicable` 时，状态服务拒绝 `work_prepare/work_claim/agent_run_bind` 和 `work_complete(status=Completed)`；非成功的 `Blocked/Failed/Cancelled` 收尾仍可进行。不适用结论由当前 LCV 提供，状态服务只执行该结论，不重新判定适用性，也不因依赖闭包中存在不适用节点就一概拒绝适用的目标节点。历史简化节点缺少 `applicability` 时沿用兼容读取及执行边界，不自动补造不适用结论。

`work_get/work_list/agent_run_list` 提供中断后的任务与运行身份登记读取，不能证明宿主实际存活或停止；跨会话核验和不明运行的阻塞规则见[调度协议](orchestration-protocol.md)。`work_claim` 必须提供当前版本，并将其响应中的 WIT `version` 作为本次认领身份。`agent_run_bind` 必须提供整数 `claim_version >= 1`，严格匹配当前 `Running` WIT 的版本、认领 Agent 和输入指纹；Run 的载荷保存 `claim_version` 和本次 `attempt`。`expected_version` 仍指待写入的 Run 对象版本，不能代替 WIT 的 `claim_version`。

`run_id` 只允许首次绑定，创建使用 `expected_version: 0`；已有 Run 无论状态如何均不得覆盖或重绑。重试可以复用宿主 Agent 上下文，但每次认领使用新的 `run_id` 和该次 `claim_version`；相同 Agent、输入指纹不代表相同认领，旧尝试的晚到绑定不得进入新尝试。

`work_complete` 按当前 WIT 的 `expected_version`、认领 Agent 和输入指纹收尾；成功完成只收敛对应认领的 `Running` Agent Run，任务修改与运行关闭在同一事务提交。关联同一 WIT、Agent 和输入的 `Running` Run 若缺少 `claim_version`，或该值不匹配完成前的 WIT 版本，成功收尾以 `STALE_CLAIM` 拒绝，WIT、Run 和审计均不变；需在确认实际执行停止或结果可收尾后通过非成功 `Blocked/Failed/Cancelled` 路径结束，再重新认领。兼容收尾保留原认领字段，并以 `claim_cleanup` 记录本次收尾所针对的 WIT 认领版本和原因，不自动补造历史认领身份；既有终态 Run 不阻塞新尝试。版本冲突时返回最新对象，不覆盖其他 Agent 的更新。

`agent_run_bind` 从读取 WIT、核对状态、认领版本、Agent、输入及当前路线，到首次登记 Agent Run，均处于同一写事务内，与任务完成串行化。绑定先提交时，后续对应认领的任务完成必须关闭该运行；任务完成先提交时，后续绑定必须拒绝，不得留下终态 WIT 对应的 `Running` 运行记录。

`work_cancel` 由协调方取消 `Prepared/Blocked` 工作项，必须提供 `expected_version`、`actor/source` 和非空 `reason`。该操作不要求当前路线仍有效，也不要求未认领任务具备 Agent 身份；只将状态改为 `Cancelled`，记录取消责任人、时间和原因，保留输入版本、路线绑定、尝试次数、已有结果与证据。版本冲突或存在关联的 `Running` Agent Run 时拒绝取消，整个操作不产生部分写入。`Running` 任务仍需先停止实际执行，再由原 `work_complete` 按认领身份、输入指纹和版本完成 `Cancelled` 收尾；`work_cancel` 不代替该路径，也不得改写 `Completed/Failed/Cancelled` 的最终结果。失效接口继续禁止直接改变 WIT 或 Agent Run。

### FIA 核对工作项

正式路线的初稿和对应产品实现分别在 `outputs` 返回版本引用，如 `FIA-orders@v1` 和 `IMP-orders@v2`。核对工作项的 `input_versions` 引用适用契约、当前 FIA 和对应 IMP，另附实际差异和构建定位信息。契约身份、消费范围及差异语义由 `dev-fia` 核实。

`work_claim`、`agent_run_bind` 和成功 `work_complete` 按工作区、变更和节点依赖闭包指纹核实最近完成的输入。FIA 取初稿和同一核对节点最近一次成功输出中较新的记录。各产品节点均须完成，任一必需版本缺失或已过期时返回 `STALE_INPUT`。新候选须使用新版本引用，重新派发核对。旧核对记录仍可追溯。

成功完成时 `outputs` 返回同一 FIA 的一个版本，`evidence` 至少给出一条非空核对证据引用。无变化复用当前版本，有确认变化时更新为后继版本。未确认的漂移按影响标 `NeedsReview` 并以 `Blocked` 保留阻塞原因和证据。服务不代替专业确认，也不自动提升基线或验收状态。

## 专业产物登记与历史读取

对应专业 Skill 保有产物的语义、状态和版本责任。正式持久化流程由具备专业执行权限的上下文先校验产物，再使用 `artifact_put` 登记自己的版本化产物和依据；Claude Code 由独立 `dev-specialist` Agent 执行，`dev-orch` 仅用 `artifact_list/artifact_get` 读取核对且不获得写权。专业上下文无登记工具时明确报告缺口，不宣称产物已经持久化。`artifact_get` 可按编号读取当前版本，或按 `version` 精确读取审计中的历史快照，不受 `audit_list` 最近事件窗口限制。状态服务保存信封和最小必要结构，不代替专业内容评审，也不把内部 JSON 当作用户报告。

## 列表读取与分页

`artifact_list/work_list/agent_run_list/handoff_list` 保留数组返回，先按类型、状态及任务或 Agent 身份筛选，再按 `updated_at` 降序、`object_type/object_id` 升序排列。每页默认 100 条，最多 200 条；不能把单页结果当作全部对象。

需要继续读取时，从上一页最后一条记录复制 `updated_at/object_type/object_id` 三个字段组成可选的 `after` 对象，保持工作区、变更和筛选参数不变，再请求下一页。例如：

```json
{"after":{"updated_at":"2026-10-22T00:00:00.000Z","object_type":"ARTIFACT","object_id":"REQ-001"},"limit":100}
```

返回条数小于 `limit` 时遍历结束；满页时继续请求，包括必要的最后一个空页。游标保留排序位置，即使时间相同也不会重复上一页。列表读取不是跨请求快照：恢复期间有并发更新时，应重新扫描并按对象身份与版本核对；实际写入仍由 `expected_version` 和路线、输入指纹阻止过期结果覆盖。

MCP 工具结果始终在 `content` 中保留 JSON 文本；只有非空、非数组的对象结果才附加 `structuredContent`。列表与未找到对象的 `null` 结果应从 JSON 文本读取，不依赖非对象的结构化字段。

## 并发与审计

以下为状态服务必须统一保证的机械不变量；专业结论和授权证据仍按各自契约校验：

| 对象或操作 | 不变量 |
| --- | --- |
| LCV | 同一变更至多一个 `Current`；既有路线内容不可原地改写，后继创建与旧视图替代同事务完成 |
| WIT 与 Agent Run | Run 单次绑定；绑定时核对认领版本、任务运行状态、归属、输入及路线；任务收尾与对应认领运行关闭同事务完成，绑定与收尾串行化 |
| 版本与审计 | 写入按 `expected_version` 比较版本；对象修改和不可变审计事件同事务提交或回滚 |
| 通用失效 | 不得绕过对象专用状态转换、恢复终态或旧路线、直接修改 WIT/Agent Run/Promotion，或提升专业结论 |

- 每次写入必须提供 `expected_version`、`actor` 和 `source`。
- 状态服务使用事务和乐观版本控制；版本不匹配时拒绝写入。
- 每次变更写入不可变审计事件，记录对象、旧版本、新版本、操作者和来源。
- 输入失效时先停止运行任务，再登记失效对象和替代版本。

## Promotion

Promotion 只登记正式产物写入意图，不执行文件复制或写入：

1. `promotion_prepare` 记录来源版本、目标路径、预期哈希和授权要求。
2. 对应专业 Agent 在用户明确授权后写入最终产物。
3. `promotion_confirm` 记录实际路径、内容哈希、责任人和证据。

该流程按任务需要启用，不要求每次普通最终写入都建立 Promotion。拥有产物和写入权限的专业上下文负责准备与确认；Claude Code 对应 `dev-specialist` 的工具映射见[平台调度映射](platform-mapping.md)。准备记录不增加写入授权；用户或项目已经明确授予且仍有效的目标和范围授权可以复用。确认前核对实际文件路径、内容哈希和依据，工具不可用或核对失败时保留未确认状态；不能用确认记录代替实际写入。

未确认 Promotion 不得被描述为已经进入项目。中间状态服务永远不能通过目标路径直接写项目文件。

## 失败与保留

状态服务不可用时不得在项目中创建备用目录。调度器默认退回 `route-only`；只有用户已经要求在当前会话实际推进、所需执行权限与独立隔离可用，且任务不要求
中断恢复或正式控制对象持久化时，才允许使用 `session-coordinate`。该模式只保留会话内工作状态，
必须报告 `state_persistence: none`，不得生成或宣称已持久化的 `CHG/HOF/LCV/WIT`。需要可恢复状态时仍为 `route-only`。

关闭的持久化变更可以归档但不自动删除，开放变更禁止自动清理。附件和原始日志的保留期由部署策略配置，控制对象及审计记录默认长期保留。

状态库不得保存凭据、访问令牌、私钥、完整生产数据或无界原始日志；只保存完成追踪所需的最小结构化信息、摘要、哈希和引用。
