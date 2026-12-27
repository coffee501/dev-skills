# 验证内部产物契约

## 目录

- [使用原则](#使用原则)
- [RUN](#run)
- [EVD](#evd)
- [DEFECT](#defect)
- [GATE](#gate)
- [交接包](#交接包)

## 使用原则

本文件只定义套件内部记录和交接。正式产物遵循共享信封并引用版本化来源。G3 前的设计验证可用 `DVAL`、设计版本和隔离探针身份作为 `RUN/EVD` 来源；无需产品 `IMP/REV`，不生成正式 G5 `GATE`。未知内容明确标记，不虚构编号、环境、责任人或授权。下面字段是语义模板，不要求所有项目采用同一存储格式。面向用户的验证结果结构见 [outline.md](outline.md)。

8.0/8.1 的 `Valid EVD` 必须通过 `applies_to` 绑定非空被测版本和环境身份。被测版本可以使用
`target/candidate_version/code_version/build_version/contract_version` 中任一字段；环境可以使用
`applies_to.environment` 或显式顶层 `environment`。身份值使用非空字符串，或具有非空 `locator`
及 `version/digest` 的对象，空容器不构成版本身份。`run_ref/test_refs/expected_sources` 必须为完整
编号加版本或摘要，例如 `RUN-001@v1`、`TEST-local@v1`；这些引用必须同时保留在 `sources` 中。
`validity` 必须是对象。未设置证据到期时间时，可使用 `freshness_until: null`。
校验器维持 7.x 最低结构兼容；旧记录通过结构校验不表示它具备关键门禁所需的证据强度。

## RUN

```yaml
protocol_version: DEV-SUITE-8.0
id: RUN-001
type: validation-run
change: CHG-PENDING-001
version: 1
status: Passed
owner: validation-owner
objective: 验证目标
sources: [TC-001@v1, IMP-001@v2, BUILD-001@v1, REV-001@v1]
applies_to: {target: commit-or-build, environment: test-environment}
test_refs: [TC-001@v1]
commands: [safe-command-summary]  # 纯人工执行填 []，在 attempts 中记录步骤与观察
limits: {timeout_seconds: 600, concurrency: 1}
attempts: []
cleanup: {status: completed, residuals: []}
evidence: [EVD-001@v1]
risks: []
updated_at: 2026-01-01T00:00:00+08:00
```

## EVD

```yaml
protocol_version: DEV-SUITE-8.0
id: EVD-001
type: validation-evidence
change: CHG-PENDING-001
version: 1
status: Valid
owner: validation-owner
sources: [RUN-001@v1, TC-001@v1, AC-001@v1]
run_ref: RUN-001@v1
test_refs: [TC-001@v1]
expected_sources: [AC-001@v1]
observations: []
raw_locators: []
integrity: {algorithm: sha256, digest: value-or-pending}
applies_to: {target: commit-or-build, environment: test-environment}
validity: {freshness_until: null, invalidation_conditions: []}
redaction: {applied: false, notes: []}
evidence: []
risks: []
updated_at: 2026-01-01T00:00:00+08:00
```

## DEFECT

```yaml
protocol_version: DEV-SUITE-8.0
id: DEFECT-001
type: validation-defect
change: CHG-PENDING-001
version: 1
status: Open
owner: pending
sources: [RUN-001@v1, EVD-001@v1]
applies_to: {target: commit-or-build, environment: test-environment}
run_ref: RUN-001@v1
evidence_refs: [EVD-001@v1]
test_refs: [TC-001@v1]
classification: ProductFailure
expected_source: AC-001@v1
observed_result: 实际结果
reproducibility: confirmed-or-unknown
impact: 已观察到的影响
route_to: dev-impl
revalidation_conditions: []
evidence: [EVD-001@v1]
risks: []
updated_at: 2026-01-01T00:00:00+08:00
```

## GATE

```yaml
protocol_version: DEV-SUITE-8.0
id: GATE-001
type: validation-gate
change: CHG-PENDING-001
version: 1
status: Pass
confirmation: Suggested
confirmation_record: null
owner: validation-owner
sources: [VAL-001@v1, DVAL-001@v1, RUN-001@v1, EVD-001@v1]
applies_to: {target: candidate-version, environment: test-environment}
rule_version: gate-policy-version
rule_increment_ref: RULEINC-001@v1
candidate: {id: build-or-candidate-id, version: candidate-version}
# 外部基准沿用 RULEINC.base 的 rule_library_version 和 external_snapshot，整项替换以下 Git 示例。
base: {repository: canonical-project-identity, commit: immutable-git-sha, rule_library_version: rules-v3}
rule_entry_scope:
  - {rule_id: RULE-017, version: 2, operation: modify}
validation_targets: [VAL-001@v1, DVAL-001@v1]
run_refs: [RUN-001@v1]
evidence_refs: [EVD-001@v1]
defect_refs: []
target_results:
  - target_ref: VAL-001@v1
    result: Pass
    evidence_refs: [EVD-001@v1]
    unmet_conditions: []
  - target_ref: DVAL-001@v1
    result: Pass
    evidence_refs: [EVD-001@v1]
    unmet_conditions: []
execution_summary:
  selected: 1
  executed: 1
  passed: 1
  failed: 0
  blocked: 0
  skipped: 0
  not_run: 0
missing_or_expired: []
failures: []
quarantined_or_skipped: []
unverified_scope: []
risk_acceptances: []
reason: 结论依据
invalidation_conditions: []
revalidation_conditions: []
next_responsibility: dev-orch
handoff_refs: []
evidence: [EVD-001@v1]
risks: [remaining-risk-or-ref]
updated_at: 2026-01-01T00:00:00+08:00
```

`GATE` 是一次完整验证或正式G5评估的闭环产物。`run_refs/evidence_refs/defect_refs` 分别引用执行、证据和已识别缺陷；没有缺陷时保留空列表。`target_results` 必须逐一覆盖 `validation_targets` 中的 `VAL/DVAL`，不允许总体结论掩盖局部失败或阻塞。`execution_summary` 只用于阅读，不能以数量或通过率替代聚合规则。`unverified_scope` 记录未被当前证据覆盖的适用范围；共享 `risks` 字段在 `GATE` 中表示结论形成后仍存在的剩余风险。

首版写入前对照执行前的范围记录。已明确排除的工作在 `reason` 记录依据，不写入 `unverified_scope`。例如目标仅为组件验证且全部必测条件均有有效证据时，可写 `"unverified_scope": [], "reason": "按 RUN-001@v1 仅验证组件，真实联调不在本次目标内"`。若联调是必测项但无法执行，则使用稳定缺口引用，如 `"unverified_scope": ["GAP-001"]`，逐目标保留阻塞状态。不得用 `risks` 替代范围内缺口。

规则变更证据应从实际运行记录核实版本，并在首次保存前逐份核对。`EVD.applies_to` 包含 `target`（按对应 RUN 原样记录）、`environment` 和 `candidate_version`（与 `RULEINC.candidate.version` 完全相同）。不要只写在 EVD 顶层。结构化目标保留原始定位和版本字段。核对每份证据的运行引用、时效和环境，再将增量、门禁与全部证据传给 `validate_rule_increment.py`。缺失或不一致时先查原始记录，必要时重跑。

用于开发变更合入的 GATE 在最终校验时还须提供 `rule_coverage`，每行包含版本化的 `rule_ref/ac_ref/test_ref/target_ref`，分别对应规则条目、验收、测试用例和验证目标。按增量中的 rule_acceptance 对应关系逐条核实确认记录和测试设计，覆盖增量中全部条目及其 sources 中的全部适用 AC。对应目标的同一份证据须同时引用该 AC 和 TC。授权例外仍需证据，不能替代覆盖。普通验证、存量补录和预览不强制此表。

当门禁用于规则库合入时，`GATE` 必须额外给出 `rule_increment_ref`、`candidate`、`base` 和 `rule_entry_scope`。`rule_version` 始终表示门禁政策版本，不能替代业务规则或规则增量版本。`rule_increment_ref` 精确指向 `RULEINC-id@version`；后三个字段必须与 `dev-spec` 的增量逐字段、逐对象、按顺序一致。绑定只证明门禁声称覆盖同一对象，不能替代 `dev-spec` 的联合校验、证据实际状态或责任方确认。

8.0 `GATE` 必须包含 `confirmation_record`。`Suggested` 时该字段固定为 `null`；`Confirmed` 时必须为对象，并包含非空的 `confirmed_by`、带时区的 `confirmed_at`、非空 `scope` 以及非空 `basis` 引用列表。只有确认级别和确认记录同时满足约束时，才能表达正式确认；不得仅把字符串从 `Suggested` 改为 `Confirmed`。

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
