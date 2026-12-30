# 验证内部产物契约

## 目录

- [使用原则](#使用原则)
- [RUN](#run)
- [EVD](#evd)
- [DEFECT](#defect)
- [GATE](#gate)
- [交接包](#交接包)

## 使用原则

本文件只定义套件内部记录和交接。正式产物遵循共享信封并引用版本化来源。G3 前的设计验证可用 `DVAL`、设计版本和隔离探针身份作为 `RUN/EVD` 来源；无需产品 `IMP/REV`，不生成正式 G5 `GATE`。未知内容明确标记，不虚构编号、环境、责任人或授权。项目可沿用本地存储格式。交换正式 JSON 时遵循下列字段、类型和状态约束，按实际记录填写，不从说明推断通过、确认或授权。面向用户的验证结果结构见 [outline.md](outline.md)。

8.0/8.1 的 `Valid EVD` 必须通过 `applies_to` 绑定非空被测版本和环境身份。被测版本可以使用
`target/candidate_version/code_version/build_version/contract_version` 中任一字段；环境可以使用
`applies_to.environment` 或显式顶层 `environment`。身份值使用非空字符串，或具有非空 `locator`
及 `version/digest` 的对象，空容器不构成版本身份。`run_ref/test_refs/expected_sources` 必须为完整
编号加版本或摘要，这些引用必须同时保留在 `sources` 中。
`validity` 必须是对象。未设置证据到期时间时，可使用 `freshness_until: null`。
校验器维持 7.x 最低结构兼容；旧记录通过结构校验不表示它具备关键门禁所需的证据强度。

四类记录都包含 `protocol_version`、`id`、`type`、`change`、`version`、`status`、`owner`、`sources`、`applies_to`、`risks`、`evidence`、`updated_at`。协议版本和标识来自本次变更，来源、适用范围、证据、风险与时间按实记录。`status` 使用对应类型的状态，不能从其他产物的结论推定。

## RUN

`validation-run` 使用 `RUN-` 前缀，状态为 `Planned / Ready / Running / Passed / Failed / Blocked / Aborted`。

- `objective` 与 `test_refs` 来自批准的目标和用例。`limits` 记录获准的超时、并发等限制。
- `commands` 列出实际执行的命令摘要。纯人工执行填 `[]`，在 `attempts` 记录步骤和观察。`Passed/Failed` 的 `attempts` 必须是非空列表，逐次用文本或对象保留首次执行及每次重试的实际记录。命令计划或备注不能代替执行。全部尝试均为 Skipped 或 NotRun 时不得报 Passed/Failed。确认范围须有实质内容，空白列表项无效。
- `cleanup` 记录清理状态和残留。不得预填清理完成。

## EVD

`validation-evidence` 使用 `EVD-` 前缀，状态为 `Valid / Expired / Revoked`。

- 从实际运行和测试计划取得 `run_ref`、`test_refs` 和 `expected_sources`。按上文绑定被测对象、环境和 `sources`。
- `observations` 记录实际观察，`raw_locators` 指向可回查的原始记录。有效证据两者均为非空列表。实测空值用 `actual` 显式表达，观察和定位规则见[证据模型](evidence-model.md)。
- `validity` 记录时效与失效条件。按实际情况记录完整性信息 `integrity` 和脱敏情况 `redaction`，不虚构摘要或核验结果。

## DEFECT

`validation-defect` 使用 `DEFECT-` 前缀，状态为 `Open / Triaged / Resolved / Closed / Superseded`。

- `run_ref`、`evidence_refs` 和 `test_refs` 指向本次执行、证据与受影响用例。用 `expected_source` 对照 `observed_result`，说明可复现性 `reproducibility` 及已观察到的影响 `impact`。
- `classification` 按[失败治理](failure-governance.md)取值，依据不足时保留 `Unknown`。`route_to` 依据问题归属决定，`revalidation_conditions` 记录复测条件。

## GATE

`validation-gate` 使用 `GATE-` 前缀，状态为 `NotAssessed / Pass / Fail / Blocked / Expired`。根据聚合政策和逐目标证据确定结论，`confirmation` 单独反映确认级别。

- `target_results` 每项含 `target_ref`、`result`、`evidence_refs`、`unmet_conditions`。普通门禁按集合核对目标，不能重复或遗漏。绑定规则增量时还须与目标顺序完全一致。
- `execution_summary` 按实际执行统计 `selected`、`executed`、`passed`、`failed`、`blocked`、`skipped` 和 `not_run`。
- `reason` 解释判断依据，`invalidation_conditions` 与 `revalidation_conditions` 分别列出失效和重新验证条件，`next_responsibility` 与 `handoff_refs` 说明下一责任方及交接引用。

`GATE` 是一次完整验证或正式G5评估的闭环产物。`run_refs/evidence_refs/defect_refs` 分别引用执行、证据和已识别缺陷；没有缺陷时保留空列表。`target_results` 必须逐一覆盖 `validation_targets` 中的 `VAL/DVAL`，不允许总体结论掩盖局部失败或阻塞。`execution_summary` 只用于阅读，不能以数量或通过率替代聚合规则。`unverified_scope` 记录未被当前证据覆盖的适用范围；共享 `risks` 字段在 `GATE` 中表示结论形成后仍存在的剩余风险。

首版写入前对照执行前的范围记录。已明确排除的工作在 `reason` 记录依据，不写入 `unverified_scope`。范围内全部必测项都有有效证据时，`unverified_scope` 可为空列表。必测项未覆盖时以稳定引用记录缺口，逐目标保留受阻状态。不得用 `risks` 替代范围内缺口。

规则变更证据应从实际运行记录核实版本，并在首次保存前逐份核对。`EVD.applies_to` 包含 `target`（按对应 RUN 原样记录）、`environment` 和 `candidate_version`（与 `RULEINC.candidate.version` 完全相同）。不要只写在 EVD 顶层。结构化目标保留原始定位和版本字段。核对每份证据的运行引用、时效和环境，再将增量、门禁与全部证据传给 `validate_rule_increment.py`。缺失或不一致时先查原始记录，必要时重跑。

用于开发变更合入的 GATE 在最终校验时还须提供 `rule_coverage`，每行包含版本化的 `rule_ref/ac_ref/test_ref/target_ref`，分别对应规则条目、验收、测试用例和验证目标。按增量中的 rule_acceptance 对应关系逐条核实确认记录和测试设计，覆盖增量中全部条目及其 sources 中的全部适用 AC。对应目标的同一份证据须同时引用该 AC 和 TC。授权例外仍需证据，不能替代覆盖。普通验证、存量补录和预览不强制此表。

当门禁用于规则库合入时，`GATE` 必须额外给出 `rule_increment_ref`、`candidate`、`base` 和 `rule_entry_scope`。`rule_version` 始终表示门禁政策版本，不能替代业务规则或规则增量版本。`rule_increment_ref` 精确指向 `RULEINC-id@version`；后三个字段必须与 `dev-spec` 的增量逐字段、逐对象、按顺序一致。`base` 沿用增量的 `rule_library_version` 和 Git 的 `repository/commit` 或外部来源 `external_snapshot`，两种来源互斥。绑定只证明门禁声称覆盖同一对象，不能替代 `dev-spec` 的联合校验、证据实际状态或责任方确认。

8.0/8.1 `GATE` 必须包含 `confirmation_record`。`Suggested` 时固定为 `confirmation_record: null`；`Confirmed` 时必须为对象，并包含非空的 `confirmed_by`、带时区的 `confirmed_at`、非空 `scope` 以及非空 `basis` 引用列表。只有确认级别和确认记录同时满足约束时，才能表达正式确认；不得仅把字符串从 `Suggested` 改为 `Confirmed`。

定向验证、缺陷复测或专项实验可以只产生 `RUN/EVD/DEFECT`；只有其改变阶段门结论或用户要求正式聚合时才创建或更新 `GATE`。代码、契约、配置、预期、环境、证据或规则变化时，创建新版本或后继 `GATE`，不得静默覆盖历史。

8.0/8.1 `GATE Pass` 还须具有非空且版本化的 `validation_targets/run_refs/evidence_refs`，每个
`target_results.evidence_refs` 必须非空且属于总体证据列表。历史执行摘要中的失败次数不直接决定当前门禁；
首次失败和重试可以保留，同时由当前证据、逐目标状态与正式例外形成结论。

非通过的逐目标状态必须如实保留；总体 `Pass` 只有在 `risk_acceptances.scope` 精确覆盖该目标引用时
才允许。当前 `unmet_conditions/missing_or_expired/failures/quarantined_or_skipped/unverified_scope`
中的每项也必须具有独立的、精确匹配的授权范围；该项使用非空引用字符串或带非空 `id` 的对象。
不以一个泛化目标批准自动豁免该目标的全部未满足条件。

`risk_acceptances` 使用结构化记录：非空 `accepted_by/authority/reason/tracking_ref`、匹配总体
`rule_version` 的规则版本、非空引用列表 `scope`、带时区且晚于本次 `updated_at` 的 `expires_at`，
以及非空 `invalidation_conditions` 列表。校验器只检查范围、规则版本和本次评估时间的静态自洽性，
不能证明引用的权限、聚合规则实际允许例外或外部证据真实性；门禁责任方仍须核对这些来源，并在期限
或条件变化后重新评估。无当前有效证据的目标不能仅凭风险接受被包装为已验证。

## 交接包

使用共享 `HOF` 信封，并补充来源 `RUN/EVD/DEFECT/GATE`、首次失败、失败分类及置信边界、被测版本与环境、受阻测试和门禁、可继续范围、目标流程需要交付的内容以及重新验证条件。

向套件外部交付流程提供信息时，必须明确 `GATE` 结果和确认级别、适用候选、有效证据、例外、残余风险和失效条件；不得写成外部交付批准。
