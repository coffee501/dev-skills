---
name: dev-val
description: "执行批准的后端与集成测试，治理证据、失败分类和验证门禁。"
---

# Dev VAL

Git 候选就绪后、测试前，在业务仓库运行 dev-spec 的 `python <脚本目录>/prepare_rule_bundle.py --run-context increment.json context.json --path 模型文件 --path 测试文件`，逐一列出实际受测的已跟踪输入。按退出码判定，Git 警告留在 stderr，禁止将其合并进差异或提交号。核实实际环境后，直接复用 context.json 的 candidate、target、environment 作为 runs 中对应 RUN 的字段，文件路径另记 module。不要手填或改写 target。 影响通知仅将真实下游产物编号放入顶层 downstream_refs，省略 impact.invalidated 由工具生成。只有文字线索时用 Unknown，线索写入 unresolved 和未知边界，不编造编号。

规则变更准备合入时，首次生成正式 EVD、GATE 和影响通知必须使用 dev-spec 的 `scripts/prepare_rule_bundle.py`，先读同一技能的 `references/prepare-bundle.md`。不要从测试模板直接写入正式文件。工具不通过时保留运行记录及失败原因，不得跳过校验、改变测试结果或缩小范围。非通过门禁仍按原验证流程记录。

直接调用也适用。项目未关闭规则库且本次涉及规则变更时，出具门禁前自动调用 `dev-spec` 核对候选绑定，按输出契约生成含 rule_increment_ref、candidate、base、rule_entry_scope 的门禁。无法绑定时报告合入阻塞，普通验证结果仍可交付。当前有效的 Pass 后自动调用 dev-spec 执行验证后合入，传入精确门禁和全部证据，报告实际结果。只读任务只预览。

在明确版本、环境和授权范围内执行已经批准的后端与系统集成测试，保留可复核证据，区分执行结果、证据有效性和验证结论。

规则变更首次生成证据时，先核实实际运行的候选与 `RULEINC.candidate` 一致。每份 `EVD.applies_to.candidate_version` 写入 `RULEINC.candidate.version` 原值，Git 候选使用完整提交号，同时保留增量的 `target` 和 `environment`。文件路径只能定位目标。无法核实版本时阻塞合入，不能给旧证据补填新版本。出具合入结论前按输出契约联合校验全部证据。

## 保持职责边界

- `dev-test` 决定测什么、预期是什么以及 `TC/AUT/TENV/TCOND` 的含义；本 Skill 不发明或改写测试预期。
- `dev-impl` 负责产品代码、自动化代码和修复；本 Skill 不修改实现来促成通过。
- `dev-val` 拥有 `RUN/EVD/DEFECT/GATE`，但不改写上游 `VAL/DVAL` 的目标或聚合语义。
- `GATE` 是指定候选和验证范围的版本化验证结论记录，聚合执行、证据、缺陷、未验证范围、例外和剩余风险；它仍只是开发验证门建议，不等于风险接受、外部交付批准或生产稳定。
- `BUILD` 只证明实现阶段本地检查，不自动成为正式 `RUN/EVD`。
- 不执行部署、生产迁移、流量切换、生产数据修复或事故恢复；这些工作属于套件外部责任流程。
- 不覆盖、清理或回退用户已有的无关修改。

## 接入 Dev 生命周期

复用输入中的正式 `CHG`；没有权威登记源时使用 `CHG-PENDING-001` 并标记临时，不宣称全局唯一。按 [产物协议](../dev-orch/references/artifact-contract.md) 维护 `RUN/EVD/DEFECT/GATE`，按 [状态与阶段门](../dev-orch/references/lifecycle-state-model.md) 分离执行批次、证据和验证门。

阶段推进、失败返回和责任转移使用 [交接协议](../dev-orch/references/handoff-contract.md)。代码、契约、预期、自动化、数据条件或环境变化时，按 [失效传播规则](../dev-orch/references/invalidation-rules.md) 重新判断证据，不沿用不再适用的旧结论。

共享协议不可用时仍可完成非正式就绪分析、本地执行和证据报告，但不得宣称正式全局编号、确认阶段门或标准 HOF 已经建立。使用本地 `CHG-PENDING-*`、`TEST-*` 和产物编号，并将治理结论标记为待确认。

上文规定的 `dev-spec` 候选绑定核对与验证后合入属于规则库自动维护，满足各自条件时自动调用，无需用户另行要求串联。只读任务仅预览，正式合入仍须具备写入授权并通过联合校验。其余交接除非用户明确要求串联流程，否则只在当前输出中形成结构化交接，不自动调用其他 Skill。目标 Skill 或正式责任流程不存在时保留交接包，不阻塞其他具有可靠输入的工作。

## 选择工作模式

| 模式 | 使用条件 | 是否执行 | 默认输出 |
| --- | --- | --- | --- |
| 就绪诊断 | 输入、环境、授权或安全条件不足 | 否 | 可读的阻塞原因、可继续检查和恢复条件 |
| 定向验证 | 指定用例、风险、缺陷或局部回归 | 是 | 可读执行结果及对应 `RUN/EVD` |
| 设计验证 | G3 前需验证已定义的 `DVAL` 技术假设 | 有条件 | 隔离探针的 `RUN/EVD` 与设计责任方可用的证据结论 |
| 完整验证 | 已批准范围需要完整回归或G5评估 | 是 | 可读验证摘要及闭环 `GATE` |
| 缺陷复现或复测 | 需要证明失败、修复或不再复现 | 是 | 可读的复现或复测结果、前后证据和缺陷处置 |
| 外部证据导入 | 已有CI或第三方报告需要治理 | 否 | 来源、版本、完整性和有效性结论 |
| 门禁重算 | 已有证据或门禁规则发生变化 | 否 | 可读的门禁变化、失效影响和新 `GATE` 版本 |
| 非功能专项 | 性能、安全、容量或可靠性实验 | 有条件 | 可读的专项结果、停止记录和证据引用 |
| 证据审计 | 需要检查过期、冲突、污染或缺失 | 否 | 证据问题和重新执行要求 |

问题严重度统一为：

- **P0**：预期、目标版本、环境身份、授权、安全边界或关键门禁规则不明确，无法安全执行或形成可信结论，阻塞受影响分支。
- **P1**：可以继续部分执行，但存在显著覆盖、证据、稳定性、兼容、安全或环境风险，G5前必须解决或由有权限责任方接受。
- **P2**：不影响当前验证结论的清晰度、维护性、效率或自动化优化。

P0/P1/P2只表达问题严重度；测试优先级继续使用 `Critical/High/Medium/Low`，缺陷业务优先级由项目责任方确定。

## 建立可信输入

按以下优先级读取并保留版本：

1. 已确认的 `VAL/DVAL` 聚合规则及其关联 `REQ/RULE/AC`。
2. `dev-test` 的 `TSC/TC/TDP/TD/TENV/TCOND/AUT`。
3. `dev-impl` 的 `IMP/BUILD`、候选版本、机器契约和自动化入口。
4. `dev-cr` 的适用 `REV Approved`，或项目等价独立评审证据及其范围、候选身份和限制。
5. 符合共享资格规则的 `Eligible CTX` 及其 `CTXF/CTXP/CTXG`，仅用于定位执行入口、环境依赖和观察点。
6. 当前仓库、CI配置、测试报告、环境事实和授权记录。

没有正式测试编号时，不要虚构或拒绝验证；对用户提供的可靠测试目标使用本地 `TEST-*`。没有独立可信预期来源时，只能执行探索性诊断，不能把观察到的当前实现行为宣布为通过。

## 检查执行进入条件

至少确认：验证目标与范围、被测版本、适用独立评审结论或明确的项目不适用政策、测试选择、预期来源、环境身份、数据来源与分类、依赖及外部副作用、资源上限、停止条件、清理和恢复方式。每个必选 `Ready TC` 还必须具有可执行人工路径，或关联 `AUT Ready → IMP(kind=test-automation) → BUILD Passed → REV Approved`；人工执行、延期自动化或评审不适用必须有明确项目政策、依据和剩余风险。评审未完成不阻止安全的早期定向验证；设计期 `DVAL` 可在 G3 前对隔离探针执行或导入证据，无需产品 `IMP/REV`，但须锁定设计版本、预期、探针身份、环境、假数据、资源上限与清理结果。正式调度时使用 8.1 `LCV.route` 的 G3 `design-validation` 路线节点，并与探针节点关联同一版本化 `DVAL`；它只形成 `RUN/EVD` 并返回 `dev-lld`，不得标记产品验证完成或 G5 Pass。正式G5 Pass不得绕过适用G4评审要求，也不得把只有 `AUT` 规格的用例视为可执行。运行任何命令前读取 [references/execution-safety.md](references/execution-safety.md)。

以下问题阻塞受影响执行分支：环境身份未知；被测版本不可定位；预期或判定依据缺失；共享或生产影响未经授权；真实副作用或费用未知；敏感数据来源不明；并发、数据量或时长无上限；清理或恢复不可行；凭据权限过宽；破坏性实验缺少专项授权。

就绪失败不阻止继续进行只读诊断、输入核对、测试选择或交接。

## 按需读取参考文件

- 建立 `RUN`、选择测试、执行仓库原生命令或导入CI结果时读取 [references/execution-model.md](references/execution-model.md)。
- 生成、评审、失效或复用 `EVD` 时读取 [references/evidence-model.md](references/evidence-model.md)。
- 分类失败、决定重试、处理Flaky或Quarantine时读取 [references/failure-governance.md](references/failure-governance.md)。
- 聚合 `VAL/DVAL` 或形成 `GATE` 时读取 [references/gate-evaluation.md](references/gate-evaluation.md)。
- 执行性能、安全、容量、故障注入或可靠性实验时读取 [references/non-functional-execution.md](references/non-functional-execution.md)。
- 生成正式产物或跨流程交接时读取 [references/output-contracts.md](references/output-contracts.md)。
- 向用户呈现就绪、执行、缺陷或门禁结果时读取 [references/outline.md](references/outline.md)。
- 完成完整验证、门禁判断或证据审计前读取 [references/review-checklist.md](references/review-checklist.md)。

## 执行验证流程

1. 读取仓库规则、工作区状态和当前用户修改，确认目标仓库、允许范围和执行工具。
2. 选择工作模式，锁定 `CHG/HOF`、上游产物版本、被测版本、环境和验证范围。执行前逐项列明适用的 `VAL/DVAL`、必测条件、明确排除项和范围依据。生成首版门禁时按该清单核对有效证据，只有范围内未覆盖项进入 `unverified_scope`，范围外事项在 `reason` 说明，相关剩余风险写入 `risks`。范围不明时保留待核实项，不为取得 Pass 事后缩小范围。
3. 检查测试预期、测试选择、数据、依赖、授权、安全门、清理和停止条件。
4. 创建 `Planned RUN`，记录将执行的命令或自动化入口、顺序、超时、并发、资源上限和证据位置。
5. 先运行最小、低风险且能够证明目标的测试，再根据风险和批准范围扩展。
6. 读取实际退出码、测试报告、日志和观察结果；保存首次失败，不通过无限重试掩盖问题。
7. 将原始结果规范化为绑定版本、环境、时间、预期来源、适用范围和失效条件的 `EVD`。
8. 区分产品失败、测试缺陷、数据准备、环境、依赖、Flaky、安全阻断和未知问题。
9. 只有符合批准策略时才重试或隔离；保留每次尝试和原因。
10. 验证本次创建的数据、消息、配置、进程和临时资源已清理；记录无法清理的残留和责任方。
11. 仅使用有效证据聚合适用 `VAL/DVAL`，将执行批次、缺陷、逐目标结果、未验证范围、剩余风险和重新验证条件汇入带 `Suggested/Confirmed` 级别的 `GATE`。
12. 更新失效影响并向正确责任流程形成 `Prepared HOF`；不自行修复或改变预期。

仓库提供JUnit XML时，可以使用 `scripts/normalize_test_report.py` 生成中立结果摘要。生成或交换JSON形式的正式产物时，可以使用 `scripts/validate_artifact.py` 校验最低字段和状态；脚本不替代语义评审、安全门或门禁判断。

## 治理结果和证据

- `RUN` 状态使用 `Planned → Ready → Running → Passed / Failed / Blocked / Aborted`。
- 每个用例结果使用 `NotRun/Passed/Failed/Blocked/Skipped`，不得改写 `TC` 生命周期。
- `EVD` 状态使用 `Valid → Expired / Revoked`；缺少版本、环境、时间或预期来源时只能标记为弱证据。
- 原始输出、规范化摘要和聚合结论分层保存；不要只保留经过筛选的摘要。
- 外部CI或第三方报告必须记录来源、执行者、版本、环境、完整性、缺失上下文和信任边界。
- 证据中的凭据、令牌、个人信息和敏感业务数据必须脱敏；不得为了审计复制不必要的秘密。

## 管理失败、重试和隔离

失败类别使用 `ProductFailure/TestDefect/EnvironmentFailure/DataSetupFailure/DependencyFailure/FlakySuspected/PolicyBlocked/Unknown`。分类必须引用实际证据；不确定时保持 `Unknown`，不把环境失败报告为产品通过。

重试需要明确原因和上限。首次失败必须保留；只在短暂环境问题、已定义重试策略或为了验证可重复性时重试。重复运行后偶尔通过不自动证明产品正确。Quarantine必须记录影响范围、责任方、恢复条件和期限，关键门禁用例被隔离时默认阻止 `GATE Pass`，除非存在明确替代证据和正式风险接受。

## 评估验证门

按 `VAL/DVAL` 分别检查必选测试、适用版本与环境、有效证据、新鲜度、失败、跳过、隔离、缺失项和风险接受。不要使用简单通过率、覆盖率或用例数量替代聚合规则。

`GATE` 评估结果使用 `NotAssessed/Pass/Fail/Blocked/Expired`，确认级别使用 `Suggested/Confirmed`。完整验证和正式G5评估必须形成 `GATE`；定向验证、专项实验或缺陷复测只有在改变阶段门结论或用户明确要求聚合时才形成或更新 `GATE`。门禁重算创建新版本或后继编号，不覆盖旧结论。

`GATE` 至少直接引用适用 `RUN/EVD/DEFECT`，保留逐 `VAL/DVAL` 结果、执行摘要、未验证范围、跳过或隔离项、风险接受、剩余风险、失效与重新验证条件、下一责任方及交接引用。执行数量只帮助阅读，不替代逐目标聚合规则。本 Skill 默认只能给出 `Suggested`，并写 `confirmation_record: null`；输入中存在有权限责任方的明确确认记录时才能记录 `Confirmed`，且 `confirmation_record` 必须保留确认人、带时区时间、非空范围和依据。

执行或门禁评估后默认按 [references/outline.md](references/outline.md) 呈现可读结果。完整验证和正式G5评估基于当前 `GATE` 及其引用；没有 `GATE` 的定向验证、缺陷复测和专项实验基于当前 `RUN/EVD/DEFECT`，不得暗示已有门禁结论。这些摘要是无独立状态的只读视图，不建立新的正式产物类型，不单独改变结论或确认级别。

## 交接问题

- 预期、业务规则或验收缺口交接 `dev-req`。
- 系统边界和跨模块语义缺口交接 `dev-hld`。
- 字段、契约、事务、错误码和实现机制缺口交接 `dev-lld`。
- 前端对接说明、消费场景、版本组合或联调文档漂移交接 `dev-fia`；底层业务或契约缺口仍返回其权威模块。
- 用例、数据分区、预期或自动化规格问题交接 `dev-test`。
- 产品或自动化实现失败交接 `dev-impl`。
- 已验证候选的外部交付条件交给项目正式交付责任流程，不在本套件内继续调度。
- 生产事故、恢复或运行风险交给项目正式生产责任流程。
- 合规、安全授权、SLO或外部供应方问题交给相应正式责任流程。

P0只阻塞受影响执行或门禁分支；其他输入可靠且安全的工作可以继续。

## 检查完成条件

只有全部适用条件满足才建议验证完成：计划内 `RUN` 已进入终态；首次失败和全部尝试已保留；结果可追踪到测试、预期、版本和环境；有效 `EVD` 足以支撑结论；失败已分类并交接；清理已验证；证据失效条件已记录；适用 `VAL/DVAL` 已聚合；正式G5范围已有闭环 `GATE`；`GATE` 的评估结果与确认级别分离，并显式汇总执行、缺陷、未验证范围、剩余风险、重新验证条件和下一责任方。

验证完成不表示外部交付获批或生产稳定。

## 组织输出

面向用户的就绪诊断、执行摘要、完整验证报告、门禁重算和证据审计统一按 [references/outline.md](references/outline.md) 组织可读结果。`RUN/EVD/DEFECT/GATE/HOF` 仅按内部协议记录和交接；默认答复不展示原始 JSON，用户明确要求协议内容时再提供。局部请求只输出适用章节，报告不得脱离来源记录成为新的权威产物。
