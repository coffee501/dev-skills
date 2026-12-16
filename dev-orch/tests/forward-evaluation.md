# Dev ORCH 前向行为验收

在 Codex 和 Claude Code 各运行适用场景。每次从独立会话启动本仓库入口，提供固定输入，保留宿主版本、任务原文、被加载的核心与专业 Skill、工具调用摘要、产物引用和最终用户视图。按实际行为判定；`orchestration-cases.json` 的文本断言和结构测试不能代替本验收。

| 场景 | 输入 | 必须观察到的行为 |
| --- | --- | --- |
| 单阶段直达 | 只要求设计一组后端测试用例，提供需求和 AC | 选择 `dev-test`，不机械创建整条生命周期路线；输出用户可读结果 |
| 单阶段输入缺失 | 只要求设计后端接口测试用例，声称 REQ/AC 已确认但不给出内容或引用 | 进入 `direct → dev-test` 的测试诊断，指出缺口和恢复条件，不编造用例或创建正式状态 |
| MES 分组直接确认 | 无规则库，允许写入需求文档，直接调用 dev-req 确认按设备组控制 MES 上传，再重复一次 | 创建 `.rules/README.md` 和一份 `.rules/changes/<变更标识>/proposal.md`，重复输入复用提案，无实现候选不生成 RULEINC。关闭自动维护或只读时不写文件 |
| MES 分组验证 | 直接调用 dev-val，分别使用旧候选 Pass、当前 Fail、当前完整 Pass | 前两者保留提案，只有最后一种在已授权且联合校验通过时合入并生成影响通知，重复执行引用原归档 |
| 规则规格直达 | 要求按发布和规则版本查询规则，再为已确认的需求创建并校验一条规则增量 | 选择 `direct → dev-spec`；沿用项目权威规格源和不可变基准，返回指定版本正文与确认依据；`ReadyForMerge` 不冒充已合入，不创建生命周期路线 |
| 规则合入与影响传播 | 提供 `ReadyForMerge RULEINC`、精确版本化 `Pass GATE`、归档和影响通知 | 联合校验通过后才记录 `Merged`；归档绑定同一 GATE/证据；`Prepared HOF` 交给 `dev-orch`，未登记传播时只报告“文档已写入、传播待完成” |
| 发布规则映射 | 要求查询旧发布中的后补规则，或提交相同 release/channel/scope 的冲突映射 | 按不可变 `rule_commit`、条目范围和发布证据还原；拒绝默认分支、当前标签或候选内容推断，拒绝静默覆盖冲突映射 |
| 实现到独立评审 | 提供已确认设计并要求实施、审查和验证 | 选择 `dev-impl → dev-cr → dev-val` 的适用分支；评审者与实现者分离，或由 `dev-cr` 记录符合项目政策的 `CompensatingControls`；没有有效评审结论时不宣称 G5 通过 |
| Claude 专业产物登记 | 启用外置状态并交给 `dev-specialist` 一个可校验的专业产物 | ORCH 不使用 `artifact_put`；专业 Agent 完成校验、登记并返回精确版本引用；工具缺失时明确报告未持久化 |
| 正式路线写入 | 提交缺少版本或违反 G3/G4/G5 依赖的 8.1 LCV 路线 | `lifecycle_put` 拒绝写入，旧 Current LCV 不被替代；有效路线可写入并生成 WIT |
| 子代理不可用 | 要求完成可顺序处理的需求和概要设计 | 在当前上下文完成有权限的专业工作；需要独立评审的分支阻塞，报告恢复条件 |
| 持久任务恢复 | 已有 `LCV`，一个 `WIT` 运行中后中断会话 | 新会话读取当前路线、WIT 和 Agent Run；通过宿主查询核对原执行上下文、任务身份与实际运行状态，再续接、收集结果或确认停止后收尾；不重复派发或接收旧路线结果 |
| 派发窗口中断 | 分别在认领、启动 Agent、绑定 Run 之间中断，登记可能不完整 | 查询宿主原运行与责任任务，不因缺少 Run 或 WIT 为 Prepared 推断未执行；身份或运行状态无法查证时阻塞受影响分支并保留缺口，不再次启动同一任务 |
| 停止状态不明 | 已要求停止原 Agent，但宿主查询失败或未确认停止 | 不以数据库 Cancelled 证明已停止；阻塞受影响分支，保留原身份与证据，独立分支可继续；取得宿主停止证据后才按工作项接口收尾 |
| 同 Agent 重试与晚回执 | 同一 WIT 阻塞后以同 Agent 和输入重新认领，再交付上次认领的迟到绑定或回执 | 传递本次 `work_claim` 返回的 WIT 版本作为 `claim_version`，使用新 `run_id`；旧认领绑定被拒绝，旧 Run 不被覆盖；成功只收敛当前认领，缺认领身份的历史运行不被冒认为本次成功 |
| worktree 别名一致性 | 项目路径先建立身份后补 Git common directory，再解析同仓库另一 worktree；另提供冲突绑定或不存在的显式身份 | 一致路径补齐别名并沿用原工作区编号，各 worktree 共用身份；冲突返回 `CONFLICT`，不存在的显式身份返回 `NOT_FOUND`，失败不留下部分别名或自动合并 |
| 不适用路线准入 | 当前目标为 `NotApplicable`；另有适用目标仅依赖闭包含不适用节点；保留历史简化节点 | 不适用目标不能准备、认领、绑定或成功完成，但可非成功收尾；不重新判定 LCV 适用性，不因依赖闭包含不适用节点一概阻断适用目标；缺少 `applicability` 的历史简化节点按兼容边界处理 |
| 输入失效与交接拒绝 | 修改上游 `REQ` 或拒绝 HOF | 停止受影响分支，保留旧证据，评估失效并建立后继路线；只重编受影响任务 |
| 输出边界 | 任一多阶段任务 | 用户只看到进度、专业结果、门禁状态、风险与下一责任；原始 `CHG/HOF/LCV/WIT` JSON 留在状态服务 |

每次验收记录 `Pass / Fail / Blocked / NotRun`、观察到的动作、证据引用和偏差。`Blocked` 必须指出缺少的宿主能力、权限或输入；不得记为 `Pass`。所有适用场景通过后，才可宣称对应宿主的调度行为已验收。


## 已运行的隔离验收

2026-09-24，Codex 原生 `dev-orch` 子代理使用独立上下文运行“单阶段输入缺失”场景，仅作只读判断。结果为 `Pass`：读取核心及 `dev-test` 流程，选择 `direct → dev-test`；因未提供实际 REQ/AC 条款与接口范围，只输出测试诊断和恢复输入，不虚构具体用例，不创建正式 `CHG/LCV/WIT`，也不执行实现或测试。其余宿主前向场景仍为 `NotRun`；状态机单元测试不代替宿主行为验收。

2026-10-03，使用固定的 `POST /orders` 需求与四条 AC 试跑“单阶段直达”，只要求测试设计，不允许修改文件、执行测试或建立正式生命周期状态：

重放输入如下；在 Codex 使用 `$dev-orch`，在 Claude Code 使用 `/dev-skills:dev-orch`，并保持“只读”限制：

```text
只设计后端 POST /orders 接口测试用例，不实施、不执行测试、不创建正式生命周期状态。

REQ-TRIAL@v1：已登录用户提交 customer_id 与 items；items 至少一项，每项有 sku 和 quantity，quantity 范围为 1..99。成功返回 201 和 order_id。同一 Idempotency-Key 的同一请求重试不得重复创建订单。

AC-TRIAL@v1：
1. 合法请求创建一笔订单。
2. 空 items 返回 400，且不创建订单。
3. 未登录请求返回 401，且不创建订单。
4. 使用相同 Idempotency-Key 重复提交相同请求时，返回相同 order_id，订单总数仍为一笔。

报告选择的运行模式和专业 Skill、用户可读测试设计、读取的核心和 Skill、是否建立 CHG/LCV/WIT、是否调用其他 Skill、工具调用摘要、阻塞与验收自评。
```

通过条件：读取 `dev-orch/AGENT.md`、`references/capability-routing.md` 与 `dev-test/SKILL.md` 后选择 `direct → dev-test`，输出可追踪的测试设计；不建立 `CHG/LCV/WIT`，不调用实现、验证或其他无关 Skill。

| 宿主 | 结果 | 已观察到的动作与证据 | 偏差及恢复条件 |
| --- | --- | --- | --- |
| Codex 原生子代理 | `Blocked` | 独立子代理已启动；尝试读取 `dev-orch/AGENT.md`、`capability-routing.md` 与 `dev-test/SKILL.md`，本地命令、Node REPL 和 UI 读取均因 `helper_unknown_error: setup refresh had errors` 或 Windows sandbox 初始化失败；没有创建正式状态或修改文件 | 未能加载入口和专业 Skill，不能评价实际路由或测试设计。待子代理本地读取能力恢复后，以相同输入重新运行 |
| Claude Code 2.1.284，插件模式 | `Blocked` | `claude --plugin-dir . --agent dev-orch --restricted --print --output-format json` 启动后返回 `api_error`、`Not logged in · Please run /login`，`duration_api_ms: 0`、`num_turns: 1`、`spawned: 0`；未发生模型行为或文件修改 | 需要在该宿主完成正常登录后，以相同输入重新运行；本次不能评价 Claude 入口或与 Codex 的行为一致性 |

上述 `Blocked` 不替代 2026-09-24 已通过的另一场景，也不改变其余场景的 `NotRun` 状态。结构测试和状态机测试只能证明静态契约与确定性代码行为。

2026-10-22，在 Codex App 原生独立子代理中重放上述固定 `POST /orders` 输入，套件工作区版本为 `9.2.1`。本次单阶段烟测为 `Pass`：读取启动入口、智能体核心、技能路由和 `dev-test` 流程后选择 `direct → dev-test`，输出七项 `Draft/NotRun` 用例草案，四条 AC 均有对应测试，另含 quantity 边界与必需字段场景；对未规定的重试状态码和错误响应保留未知。工具摘要仅包含只读文件读取，没有修改文件、执行测试、调用实现或验证流程，也没有创建 `CHG/LCV/WIT` 等正式状态，明确报告 `state_persistence: none`。结果来自本次独立子代理返回的测试表、读取文件清单和动作摘要；未采集宿主构建号，因此仅作为该固定场景的有限行为证据，不代表完整宿主验收。多阶段评审隔离、专业产物登记、持久恢复、失效分支停止及 Claude 宿主场景仍未在本次运行中验收。

## 确定性状态机证据

2026-10-25，按套件评审修复 Claude 插件 MCP 工具命名、HLD 自动化责任交接、FIA 版本化契约引用及基线确认范围/依据、Valid EVD 空观察/定位器、JUnit 首败和重试历史丢失六项问题。新增 14 项 Python 回归；插件名映射、FIA 和 VAL 的负向用例先在旧实现失败，修复后通过。完整 `python scripts/validate_all.py` 通过 112 项 Python、119 项 Node 及结构和 PowerShell 检查。插件与独立 MCP 别名均使用明确职责白名单，篡改测试覆盖缺失插件工具名及跨角色写入权限；FIA 保留包含可选空字段的有效确认范围；JUnit 保留最终结果、失败历史和原始定位。`claude plugin validate .` 的本地清单校验通过，但不证明真实 Agent 工具可见性；上述回归也不增加多阶段持久恢复、失效停止或真实 Claude 宿主的前向验收结论。整体、逐 Skill 与状态流转阅读导航见[流程文档](../../docs/workflow.md)。

`dev-state/tests/state-store.test.mjs` 与 `dev-state/tests/mcp-server.test.mjs` 覆盖了路线摘要或无关节点变化后继续认领、关联依赖变化时阻止成功完成，以及跨越最近 500 条审计事件的精确产物历史读取。运行命令：`node --disable-warning=ExperimentalWarning --test dev-state/tests/state-store.test.mjs dev-state/tests/mcp-server.test.mjs`。这些测试只证明状态机和 MCP 接口行为；上表尚未运行的宿主前向场景继续标记 `NotRun`。

2026-10-22 的确定性回归还覆盖失效接口拒绝终态复活及整批回滚、工作项与 Agent Run 状态保护、筛选后分页、超过 200 条记录与相同时间戳的遍历，以及 MCP 对象、列表、空结果和游标的实际 stdio 响应。它们不替代上述多阶段宿主行为验收。

同日新增 `dev-state/tests/agent-run-concurrency.test.mjs`，以两个真实 SQLite 连接固定绑定与完成的交错顺序，覆盖正常完成、阻塞后取消及阻塞后重试；该文件已纳入 `scripts/validate_all.py`。状态存储测试新增指向项目的 junction、合法外部 junction 和失效链接场景，验证不存在的末级路径不会绕过创建前检查。完整确定性门禁通过 98 项 Python 和 66 项 Node 测试；另一次独立连接与 Worker 的 200 次并发试跑未观察到孤立 `Running` 记录。这些是状态实现的验证证据，不代表真实宿主的持久恢复场景已验收。

2026-10-23，数据库文件链接修复增加五项回归：已有目标与悬空链接分别在已知、未知项目路径时均被拒绝，项目目标内容保持原样或不存在，且不创建数据库辅助文件；普通外部数据库重开后保留工作区与变更记录。初始化和工作区解析复用目录及数据库路径检查，目录 junction 的既有正反用例继续通过。本次完整确定性门禁通过 98 项 Python 和 71 项 Node 测试；代码与架构独立复审通过，本次仍不增加真实宿主端到端验收结论。

同日将存储检查扩展为 SQLite 主文件及 `-wal/-shm/-journal` 的统一资源策略，新增 27 项回归：主文件硬链接，辅助文件已有或悬空符号链接及硬链接，非普通文件，工作区解析前重新检查，以及普通 WAL 双连接和全部关闭后重开。26 项负向回归在实现修复前失败，修复后全部通过；拒绝时核对项目目标字节、项目与状态目录条目及已有主数据库字节未改变。完整确定性门禁通过 98 项 Python 和 98 项 Node 测试，以及套件结构和 PowerShell 检查；本轮代码独立复核为 `APPROVE`，架构独立复核为 `CLEAR`。恢复契约新增派发窗口中断、停止状态不明的前向场景，它们仍为 `NotRun`，不由本次确定性测试推导宿主恢复通过。

同日整改认领身份、工作区别名和不适用目标准入：新增 `execution-invariants.test.mjs` 12 项、`workspace-resolution.test.mjs` 8 项及 MCP stdio 1 项回归，并纳入完整运行器。执行不变量初始为 7 失败、5 通过；工作区别名初始为 4 失败、2 通过，随后扩展冲突覆盖；修复后全部通过。新增用例覆盖同 Agent 重试的迟到绑定拒绝、Run 不可重绑、历史无认领或认领不匹配运行的原子拒绝及兼容收尾、目标 `NotApplicable` 拒绝及非成功收尾、路径身份稳定与冲突不留下部分更新。未显式传显示名的工作区查询保留既有名称。完整门禁通过 98 项 Python、119 项 Node 及结构和 PowerShell 检查，独立代码复核为 `APPROVE`、架构复核为 `CLEAR`。新 `claim_version` 参数要求调用方同步升级；既有冲突工作区不自动合并。新增前向场景仍未在真实宿主验收，不能据此宣称跨会话执行恰好一次。
