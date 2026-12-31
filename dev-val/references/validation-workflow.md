# 正式验证与专项工作流程

规则变更首次生成证据时，先核实实际运行的候选与 `RULEINC.candidate` 一致。每份 `EVD.applies_to.candidate_version` 写入 `RULEINC.candidate.version` 原值，Git 候选使用完整提交号，同时保留增量的 `target` 和 `environment`。文件路径只能定位目标。无法核实版本时阻塞合入，不能给旧证据补填新版本。出具合入结论前按输出契约联合校验全部证据。

## 接入 Dev 生命周期

复用输入中的正式 `CHG`；没有权威登记源时使用 `CHG-PENDING-001` 并标记临时，不宣称全局唯一。按 [产物协议](../../dev-orch/references/artifact-contract.md) 维护 `RUN/EVD/DEFECT/GATE`，按 [状态与阶段门](../../dev-orch/references/lifecycle-state-model.md) 分离执行批次、证据和验证门。

阶段推进、失败返回和责任转移使用 [交接协议](../../dev-orch/references/handoff-contract.md)。代码、契约、预期、自动化、数据条件或环境变化时，按 [失效传播规则](../../dev-orch/references/invalidation-rules.md) 重新判断证据，不沿用不再适用的旧结论。

共享协议不可用时仍可完成非正式就绪分析、本地执行和证据报告，但不得宣称正式全局编号、确认阶段门或标准 HOF 已经建立。使用本地 `CHG-PENDING-*`、`TEST-*` 和产物编号，并将治理结论标记为待确认。

## 选择工作模式

沿用入口分流。就绪诊断只报告缺口；设计验证只返回隔离证据；正式定向验证保留 RUN/EVD，缺陷复测保留前后证据和处置；专项实验保留停止记录。完整验证或 G5 评估形成 GATE。仅导入核实来源、版本、完整性和有效性；审计列出证据异常和重验要求。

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
5. 按[上下文复用](../../dev-orch/references/rule-reconciliation.md)回查 `.rules/` 中验收条件的适用范围。用 `.context/` 及已有技术分析定位执行入口、环境依赖和观察点，不能用历史现状代替当前候选的实际执行结果。仅保护现状的断言失败时保留真实失败，按适用要求判断是否违规。确认旧说明失实时按同一协议反馈，不自行改写预期。
6. 当前仓库、CI配置、测试报告、环境事实和授权记录。

按 `VAL/DVAL` 回查适用的概要设计和详细设计版本，核对模块约束、`DET` 正文与契约证据，清单不能替代正文。沿用未决问题原号，复核对判定依据的影响。引用版本不一致或有适用性缺口时，只阻塞依赖该输入的目标，其他目标继续验证。

按[测试选择](execution-model.md)核对需求和设计中尚无用例或实际断言支撑的条件。增量验证保留必测项，沿共享契约和实际变化选择回归。只复用与当前候选、预期、数据和环境匹配的有效证据，缺证项安排补测或列为未验证。

## 检查执行进入条件

至少确认：验证目标与范围、被测版本、适用独立评审结论或明确的项目不适用政策、测试选择、预期来源、环境身份、数据来源与分类、依赖及外部副作用、资源上限、停止条件、清理和恢复方式。正式 G5 的每个必选 `Ready TC` 还必须具有可执行人工路径，或关联 `AUT Ready → IMP(kind=test-automation) → BUILD Passed → REV Approved`；人工执行、延期自动化或评审不适用必须有明确项目政策、依据和剩余风险。评审豁免仅替代适用范围内的 REV，仍须核对候选和构建。评审未完成不阻止安全的早期定向验证；设计期 `DVAL` 可在 G3 前对隔离探针执行或导入证据，无需产品 `IMP/REV`，但须锁定设计版本、预期、探针身份、环境、假数据、资源上限与清理结果。正式调度时使用 8.1 `LCV.route` 的 G3 `design-validation` 路线节点，并与探针节点关联同一版本化 `DVAL`；它只形成 `RUN/EVD` 并返回 `dev-dsn`，不得标记产品验证完成或 G5 Pass。正式G5 Pass不得绕过适用G4评审要求，也不得把只有 `AUT` 规格的用例视为可执行。运行任何命令前读取 [references/execution-safety.md](execution-safety.md)。

## 按需读取参考文件

- 建立 `RUN`、选择测试、执行仓库原生命令或导入CI结果时读取 [references/execution-model.md](execution-model.md)。
- 生成、评审、失效或复用 `EVD` 时读取 [references/evidence-model.md](evidence-model.md)。
- 分类失败、决定重试、处理Flaky或Quarantine时读取 [references/failure-governance.md](failure-governance.md)。
- 聚合 `VAL/DVAL` 或形成 `GATE` 时读取 [references/gate-evaluation.md](gate-evaluation.md)。
- 执行性能、安全、容量、故障注入或可靠性实验时读取 [references/non-functional-execution.md](non-functional-execution.md)。
- 生成正式产物或跨流程交接时读取 [references/output-contracts.md](output-contracts.md)。
- 向用户呈现就绪、执行、缺陷或门禁结果时读取 [references/outline.md](outline.md)。
- 完成完整验证、门禁判断或证据审计前读取 [references/review-checklist.md](review-checklist.md)。

## 执行验证流程

1. 按入口安全流程核对输入。锁定 CHG/HOF、上游及被测版本、环境；执行前逐项列明 VAL/DVAL、必测条件、排除项和范围依据。首版门禁据此核验；范围内未覆盖项进入 `unverified_scope`，范围外事项写 `reason`，剩余风险写 `risks`。范围不明时保留待核实项，不为 Pass 事后缩小范围。
2. 需要执行时先建 `Planned RUN`，记录人工步骤或执行命令、顺序、适用的超时与资源限制及证据位置。遵循入口的最小执行、结果核实、首次失败保留、受控重试和清理要求。
3. 将原始结果规范化为绑定版本、环境、时间、预期、适用范围和失效条件的 EVD。仅聚合有效证据，按下文评估门禁、更新失效影响并向相应责任方起草 `Prepared HOF`。

## 治理结果和证据

- `RUN` 状态使用 `Planned → Ready → Running → Passed / Failed / Blocked / Aborted`。
- 每个用例结果使用 `NotRun/Passed/Failed/Blocked/Skipped`，不得改写 `TC` 生命周期。
- `EVD` 状态使用 `Valid → Expired / Revoked`；缺少版本、环境、时间或预期来源时只能标记为弱证据。
- 原始输出、规范化摘要和聚合结论分层保存；不要只保留经过筛选的摘要。
- 外部CI或第三方报告必须记录来源、执行者、版本、环境、完整性、缺失上下文和信任边界。
- 证据中的凭据、令牌、个人信息和敏感业务数据必须脱敏；不得为了审计复制不必要的秘密。

## 管理失败、重试和隔离

失败类别使用 `ProductFailure/TestDefect/EnvironmentFailure/DataSetupFailure/DependencyFailure/FlakySuspected/PolicyBlocked/Unknown`。分类必须引用实际证据；不确定时保持 `Unknown`，不把环境失败报告为产品通过。

按[失败治理](failure-governance.md)区分同条件重试和修正后复测，保留首次失败、重试原因和上限。关键用例隔离默认阻止 `GATE Pass`，例外按隔离规则核对授权和替代证据。

## 评估验证门

按 `VAL/DVAL` 分别检查必选测试、适用版本与环境、有效证据、新鲜度、失败、跳过、隔离、缺失项和风险接受。不要使用简单通过率、覆盖率或用例数量替代聚合规则。

`GATE` 评估结果使用 `NotAssessed/Pass/Fail/Blocked/Expired`，确认级别使用 `Suggested/Confirmed`。完整验证和正式G5评估必须形成 `GATE`；定向验证、专项实验或缺陷复测只有在改变阶段门结论或用户明确要求聚合时才形成或更新 `GATE`。门禁重算创建新版本或后继编号，不覆盖旧结论。

`GATE` 至少直接引用适用 `RUN/EVD/DEFECT`，保留逐 `VAL/DVAL` 结果、执行摘要、未验证范围、跳过或隔离项、风险接受、剩余风险、失效与重新验证条件、下一责任方及交接引用。执行数量只帮助阅读，不替代逐目标聚合规则。本 Skill 默认只能给出 `Suggested`，并写 `confirmation_record: null`；输入中存在有权限责任方的明确确认记录时才能记录 `Confirmed`，且 `confirmation_record` 必须保留确认人、带时区时间、非空范围和依据。

执行或门禁评估后默认按 [references/outline.md](outline.md) 呈现可读结果。完整验证和正式G5评估基于当前 `GATE` 及其引用；没有 `GATE` 的定向验证、缺陷复测和专项实验基于当前 `RUN/EVD/DEFECT`，不得暗示已有门禁结论。这些摘要是无独立状态的只读视图，不建立新的正式产物类型，不单独改变结论或确认级别。

## 交接问题

预期、业务规则与验收交 dev-req，系统边界、跨模块语义、字段、契约、事务、错误码和实现机制问题交 dev-dsn。用例、数据分区和自动化规格交 dev-test，产品或自动化实现失败按[失败治理](failure-governance.md)补证，根因未明交 dev-fix，根因、范围及预期明确交 dev-impl。外部交付、生产事故和恢复、合规、安全授权、SLO 与供应方问题转项目正式责任流程。

对接说明、消费场景、联调或版本组合漂移交 dev-fia，附适用的 `FIA`、契约和候选版本、预期与实际差异及 `RUN/EVD` 证据，底层问题仍归权威方。修订候选后按影响复测，向 dev-fia 提供新证据供重核。

P0只阻塞受影响执行或门禁分支；其他输入可靠且安全的工作可以继续。

## 检查完成条件

检查适用 RUN 均已终结、所有尝试可追溯、失败已分类交接、清理已核实、证据失效条件已记录、适用 VAL/DVAL 已聚合。完整验证按入口及输出契约核实 GATE 和确认级别。验证完成不表示外部交付获批或生产稳定。
