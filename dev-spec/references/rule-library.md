# 业务规则库存储与合并

发布映射（含模拟发布）必须通过 dev-spec 的 `python scripts/validate_release_mappings.py --repository <目标项目根目录> --write <release-id>` 写入。用标准输入传入 UTF-8 JSON（Python subprocess.run 可用 input=json.dumps(mapping).encode()），文件标识仅用字母数字和点、下划线、连字符，以字母数字开头，不带路径和扩展名。工具固定生成 `.rules/releases/<release-id>.json`，禁止在 changes 下暂存或复制映射。发布凭据和回查日志可留在变更目录。写入后不带文件参数执行 `python scripts/validate_release_mappings.py --repository <目标项目根目录>` 全库检查，按正式映射的来源回查。Git 来源核对 rule_commit，外部来源核对 external_snapshot 的系统、定位和实际内容摘要；路径、冲突或回查失败不得报告完成。

## 正文与版本

- 规则库文档固定维护在目标业务项目根目录的 `.rules/`，所有路径相对该根目录。能力与流程索引为 `.rules/README.md`，正文默认按能力存入 `.rules/capabilities/<能力>/rules.md`。提案和正式增量分别为 `.rules/changes/<变更标识>/proposal.md` 和 `.rules/changes/<变更标识>/increment.json`，归档记录为 `.rules/changes/<archive-id>.md`，发布映射为 `.rules/releases/<release-id>.json`。
- 已有文档、规则登记系统或 OpenSpec 仍是权威来源时，在索引中引用稳定标识和不可变版本，不在两处维护同一正文。无权写入 `.rules/` 时仅预览并报告原因，不改写其他目录。
- 索引按业务能力记录责任方、业务流程及其正文位置、已梳理范围、待确认事项和未覆盖范围。现行规格只纳入已确认并正式写入的内容。待合入提案单列。确认表示规范口径，实现和运行证据按其版本与环境解释。
- 每条规则至少有稳定标识、名称、触发条件及适用范围、结果、适用例外、验收场景及来源。沿用已有 `REQ/RULE/AC` 和外部 ID；同一规则改名或迁移文件时沿用 ID，废止记录保留历史位置和替代引用，ID 不复用。版式沿用项目惯例，新条目可用 `WHEN / THEN` 组织验收场景。
- 单个条目通过稳定 ID、规格位置及不可变版本定位：Git 来源使用规格路径与提交，外部权威系统使用系统标识、定位及不可变快照摘要。Git 标签可用作发布入口，查询结果应解析到对应提交。发布映射至少记录发布版本、渠道和启用范围、不可变的规则文档提交或外部快照、适用规则或能力范围及发布依据；后补的存量规则通过映射关联到旧发布版本，不改写旧标签或旧映射。若旧标签中没有规则正文，查询仍按映射中的规则提交和条目范围还原。工作区视图明确标为未提交；候选记录绑定被测候选，线上查询先按发布依据选择映射，再按其规则提交或外部快照及适用范围取正文。缺少映射或证据时标为未确认，不能用默认分支、当前标签指向或候选内容推断线上口径。

## 业务流程与规则

**按业务目标组织正文。** 首次建库先从已确认的需求场景或存量资料识别入口和业务结果，再沿路径整理规则。同一目标在多次需求中演进，合入后读者应能在一处读到该版本完整的办理过程。按流程分节即可，复杂流程可拆到同一能力目录的 `<流程>.md`，从索引直达。旧库按本次触及范围逐步整理，保留原编号和可追溯位置。仅调整版式且语义不变时按文档修订处理。旧版只有条目时，按证据说明已知关系和缺口，不倒推历史流程。

**顺着一条路径读到结果。** 就地写清谁在什么条件下对什么对象做了什么、状态如何变化、谁据此继续。分支紧跟判断，写明适用的拒绝、取消、失败及恢复去向。等待时说明恢复事件，交接时核对上一步的结果能否满足下一步的前提。保留并行依赖，持续业务写清一次事件的结果和继续条件。简单操作可合写一段。没有执行顺序的权限、计算等规则可用决策表，说明适用对象、条件和结果。

**让规则与使用环节互相可查。** 独有规则就近定义。共享规则只维护一份权威定义，在各使用处引用稳定编号并说明影响判断的条件、例外和结果。跨能力时写明交给谁、接收条件和后续去向，链接对应流程。用编号或链接可反查使用处，无需另建流程编号或关系表。外部权威正文沿用原位置与不可变版本。

### 从需求变更到提案

1. 以指定版本的流程正文为基准，对照 `dev-req` 交付的确认场景。从变更环节向前找触发条件，向后追到业务结果。对共享规则反查各使用流程和受影响的上下游，区分结果改变、保持及尚未核实的范围。不得只按本次需求编号检索。
2. 在提案中按流程标出基准位置、变更前后路径、保留路径和依据。新增说明入口和去向，废止说明原入口、在途处理、替代或终止结果。可引用精确版本的完整需求段落，配合基准应能还原拟合入的整条路径。首次建库标出缺少的基准，缺证的衔接交回确认。
3. 将路径变化落实到具体规则和版本化 AC。顺序、分支或交接改变业务含义时，即使数值未变，也要新增或修订相应规则。验收既要能区分新旧行为，也要覆盖受影响规则仍须保持的场景。仅供上下文或回归的未变规则不加入 `entry_scope`，独立回归通过测试计划跟踪。需求版本和确认依据沿用原映射。

### 普通订单超时关闭示例

假设普通订单和预售订单在同一入口分流，预售有独立规则。提案说明普通订单的时限由 30 分钟改为 15 分钟，已支付分支和预售分流保持原行为。合入后的流程正文只描述该版本的办理过程。

> 创建订单后，预售订单按预售流程处理（RULE-023）。普通订单进入待支付状态。创建满 15 分钟时，若仍未支付则关闭订单（RULE-017，AC-031），已支付的订单继续履约，不因超时关闭（AC-032）。

用创建满 15 分钟仍未支付的普通订单区分新旧结果，再核对已支付和预售分支。若支付与关闭同时发生时的优先级没有依据，在索引和提案标出这一断点，交回确认，不能用上例推断。下文增量样例绑定普通订单的两个验收场景，预售规则未变。

## 自动整理与确认复用

- 在已授权范围内自动搜集现有需求、确认记录、规则正文、发布记录、实现和运行证据，按业务能力和路径整理候选条目、来源及版本、冲突、未覆盖范围和建议分类。对来源无法访问或无法核实的内容明确标记未知。套件不得把多份材料一致、结构校验通过或代码存在本身当成业务确认。
- 仅当项目认可的原始记录可定位、确认人对对应语义和范围有权、确认版本和适用范围仍覆盖当前条目，且无未解决的相反证据时，继承原确认并记录其版本、责任方、确认范围和依据。已确认的内容不要求再次人工确认；无权、缺失、过期、范围不覆盖或来源冲突时保留候选并交由 `dev-req` 协调责任方确认。确认结果可以被复用，但脚本不认证确认人的真实身份或外部记录真实性。
- 将每项工作分类为存量补录、规则语义或范围变更、无语义文档修订。存量补录可引用既有系统版本及历史需求、发布、代码或运行记录，明确每项证据的适用版本、环境和覆盖边界；历史产品版本可作为已有候选身份，不得伪造一次新开发或新验证。不同历史版本行为不同时按版本分别记录，不推断缺失版本的规则。代码或运行现状只是证据，不自动获得业务确认，也不能单独证明线上适用。
- 无语义文档修订记录修订前后差异与不改变语义的判断依据，复用既有确认；如果触发条件、范围、结果、例外或验收含义发生或可能发生变化，按规则变更或待确认处理。查询、自动整理和预览不改变权威规则；实际写入遵循用户授权及项目流程。

## 存量补录与影响评估

- 存量补录使用显式 `work_kind: baseline`，仅允许添加已存在的规则条目；增量保留已有的 `confirmation`、`base`、`entry_scope` 和 `applies_to`，并以 `baseline` 对象记录 `system_version`、版本化 `evidence_refs` 和 `authority_ref`。版本、证据和确认的范围必须支持记录的规则；缺少可继承确认或适用证据时只保留候选。补录不要求虚构新候选或新 `GATE`。归档精确绑定补录的 `baseline`、确认依据和证据引用。结构校验不证明外部证据存在、真实或确认人有权，须依照项目政策核对可信来源。
- 补录写入前运行 `python dev-spec/scripts/validate_rule_increment.py RULEINC.json`；完成后运行 `python dev-spec/scripts/validate_rule_merge.py RULEINC.json ARCHIVE.json HOF.json`。补录归档的 `baseline`、`confirmation_refs` 和 `evidence_refs` 须分别与增量及其确认依据一致；上述命令检查记录结构和绑定，不读取或验证外部依据。
- 生成新通知时总是填写 `impact_assessment`。从每个条目的 `rule_id` 和 `version` 生成 `inputs`，整数加 v 前缀，字符串逐字保留。例如整数 2 和字符串 "1.3" 对应 `["RULE-001@v2", "RULE-002@1.3"]`。逐项核对缺失、错版和重复，不能用增量版本代替条目版本。历史通知兼容规则见下。

- 影响通知可通过 `impact_assessment` 记录状态、范围和依据：`status` 使用 `NeedsReassessment`、`NoKnownImpact` 或 `Unknown`，`scope` 和 `basis` 均为非空字符串列表。`NeedsReassessment` 要求列出非空 `invalidated`；`NoKnownImpact` 要求 `invalidated` 为空；`Unknown` 可列已知候选，并记录未知边界和后续输出。不提供该对象时沿用原有非空 `invalidated` 契约。任何状态都需如实说明已知消费者和未知边界，不把未发现影响解释为已证实没有影响。

## 规则变更的增量、合入与归档

1. 按[业务流程与规则](#业务流程与规则)固定目标、不可变基准和受影响的路径、条目及场景。需要合入时形成 `RULEINC`，它是 `dev-spec` 拥有的正式 `rule-increment` 产物，`change` 复用项目 `CHG`。分别记录新增、修改、移除、重命名。修改提供完整的新条目供审阅，并明确保留的场景。保留来源和确认范围，缺少明确业务依据的文字不得作为合入输入。

   ```yaml
   protocol_version: DEV-SUITE-8.1
   id: RULEINC-001
   type: rule-increment
   change: CHG-001
   version: 1
   status: ReadyForMerge
   owner: spec-owner
   base:
     repository: canonical-project-identity
     commit: immutable-git-sha
     rule_library_version: rules-v3
   candidate:
     id: build-or-candidate-id
     version: candidate-version
   entry_scope:
     - {rule_id: RULE-017, version: 2, operation: modify}
   confirmation:
     status: Confirmed
     confirmed_by: business-owner
     confirmed_at: 2026-01-01T00:00:00+08:00
     scope: [RULE-017, AC-031, AC-032]
     rule_sources:
       "RULE-017@v2": [REQ-001@v1]
     basis: [CONF-001@v1]
   archive_identity:
     id: ARCH-2026-042
     version: 1
   sources: [REQ-001@v1, RULE-017@v2, AC-031@v2, AC-032@v1]
   applies_to: {target: candidate-version, environment: test-environment}
   evidence: []
   risks: []
   updated_at: 2026-01-01T00:00:00+08:00
   ```

   上例使用 Git 基准。外部权威源使用 `base = {"rule_library_version":"rules-v3","external_snapshot":{"system":"<权威系统>","locator":"<版本定位>","digest":"sha256:<64位小写十六进制>"}}`，省去 repository 和 commit。两种来源互斥。按授权取得快照并核对内容摘要，记录依据。脚本只校验声明格式和跨产物一致性。内容无法核实或已变化时停止合入，保留差异并重新确认基准。

   `entry_scope` 的每个对象只使用 `rule_id/version/operation`，`operation` 限 `add/modify/remove/rename`；`(rule_id, version)` 必须唯一。`candidate` 与 `base` 是增量身份的一部分，不接受空泛的“当前版本”。`confirmation.status` 只能为 `Confirmed` 才能合入，且必须有带时区的确认时间、非空范围与依据。`archive_identity` 同时确定归档身份和版本；有权威 `CHG` 时可使用稳定身份，只有 `CHG-PENDING-*` 时分配并持久化项目范围身份，记录基准、候选和增量身份，`CHG` 仅作为记录字段或别名。自动派生只适用于 `CHG-PENDING-*`，由基准、候选和增量共同形成确定性项目身份并原子独占创建。相同输入重试只能复用等价归档；同一归档身份下内容不一致必须停止。历史 `Merged` 增量不得再次执行合入。
2. 预览时按[合入检查](merge-workflow.md#合入检查)走查拟合入流程，核对重号、失效引用、遗漏场景和关联规则。不同条目影响同一场景时一并核对。基准变化导致冲突或影响已确认的语义、适用范围或证据时，交回 `dev-req` 确认，并沿[失效规则](../../dev-orch/references/invalidation-rules.md)评估重验。保留无冲突的独立范围，不要自行缩小已授权的合入范围或把部分完成记为全部完成。
3. 开发变更在增量 sources 中列全适用的版本化 AC。候选就绪前从已确认提案逐项摘录 `RULEINC.rule_acceptance`，例如再修改另一条规则时可写 `{"RULE-017@v2":["AC-031@v2","AC-032@v1"],"RULE-018@v1":["AC-033@v1"]}`。单条增量可以省略映射，此时全部 AC 均归该条。多条增量必须明确每个条目的非空 AC 列表，允许共享，不能在门禁中临时调换。映射变化时重建增量版本，不能改写历史。正式合入前和合入完成复核都要按[合入准备](prepare-bundle.md)核对 GATE.rule_coverage。按条目及验收逐项与真实测试证据关联，业务责任方仍须核实映射语义。存量补录不需要此表。整数 2 与字符串 v2 均引用同一条目版本，禁止重复或冲突操作。

   写入前运行 `python dev-spec/scripts/validate_rule_increment.py RULEINC.json GATE.json --evidence EVD-001.json ...`，传入门禁引用的全部 `EVD` JSON。预览时可用 `--preview` 查看增量与门禁的绑定，预览结果仅供审阅。`GATE` 必须为版本化且 `status: Pass`，并且和同一候选、同一规则增量版本、同一条目范围绑定：`rule_increment_ref` 精确等于 `RULEINC-id@version`，`candidate/base/rule_entry_scope` 与增量完全相同。`validation_targets` 与 `target_results[].target_ref` 必须无遗漏、无多余、无重复且按顺序完全一致；每个目标应当有有效的 `Pass`，并引用当前版本化 `EVD`。未授权的 `Fail`、`Blocked`、`Expired`、`NotAssessed`、缺失或过期证据、部分范围及旧基准均阻塞合入；候选、增量或验证范围变化后的旧结论均阻塞合入；基准变化同样阻塞。项目质量政策可以明确授权范围受限的例外。风险接受必须在本次合入校验时仍有效，并且只覆盖其声明的具体目标或未满足条件。`Suggested` 是默认技术通过级别，项目政策可要求 `Confirmed`。
4. 通过联合校验后，保留未授权范围和用户已有修改，按同一变更集更新流程、规则、索引与归档。写入后按[合入检查](merge-workflow.md#合入检查)从索引回读，核对 ID 唯一、规则与验收引用可定位、最终差异与已批准预览一致。项目有结构校验器时也运行项目校验。失败或仅部分写入时明确实际状态，从实际差异恢复或重试。状态必须与实际持久化结果一致，不得在归档或影响通知完成前宣称 `Merged` 完成。合入完成复核必须显式传入 `--gate`；归档 `gate_ref` 必须精确解析到该门禁版本，归档 `evidence_refs` 必须与该门禁的证据集合一致且无重复。必须传入门禁引用的全部 `EVD` JSON，按精确 `id@version` 复核其权威结构、`Valid` 状态、候选/环境和新鲜度：

   ```text
   python dev-spec/scripts/validate_rule_merge.py RULEINC.json ARCHIVE.json HOF.json \
     --gate GATE.json --evidence EVD-001.json ...
   ```

   门禁的 `applies_to.target` 和 `applies_to.environment` 必须与增量一致。若采用结构化标识，使用 `locator` 加 `version` 或 `digest`，证据须与对应的定位及版本或摘要匹配。证据显式声明的 `candidate_version` 必须与候选一致，每份证据的 `run_ref` 必须列在门禁的 `run_refs` 中。合入前校验同时检查证据在门禁评估时和本次校验时的有效期。证据版本的 `updated_at` 不得晚于门禁评估时间；复核已合入记录时，以原门禁评估时间检查证据和风险接受的有效期。时间字段本身不能证明证据未被篡改，历史可信性仍依赖不可变版本或可信归档。归档的 `guard_results` 必须记录 `increment_gate`、`index`、`archive` 三项，三项均须为 `Pass`。
5. 归档记录关联 `CHG` 或项目来源、`RULEINC`、受影响条目、变更原因和差异摘要、确认依据、基准版本、结果定位、适用候选和验证证据。补录没有产品实现时记录证据与不适用原因。已归档的 OpenSpec 增量可直接引用。待提交记录用结果路径和条目定位，不预填将包含归档记录的提交哈希；提交完成后以实际 Git 版本查询，避免自引用。历史正文由 Git 或外部规格源保存。归档文件使用项目内唯一 `archive-id` 命名并记录该身份及其版本；有权威 `CHG` 时优先使用其身份，只有 `CHG-PENDING-*` 时分配并持久化项目范围身份，记录基准、候选和增量身份，`CHG` 仅作为记录字段或别名。平行会话产生相同临时编号时，不得覆盖既有记录，也不得把相同编号当成相同归档身份。
6. 写入前准备并预检 `Prepared HOF` 或等价项目影响通知，正文回读通过后复核同一份通知并交接。`sources` 引用合并后的 `RULEINC@vN`；`inputs` 列出受影响规则及版本；`invalidated` 按影响评估结果列出需要复审的 `DEC/DET/IMP/TC/EVD/GATE` 候选；`preserved_behavior` 列出明确不受影响的行为；`expected_outputs` 写出重评或重验产物。通知还必须分别列出已知消费者和未知消费者覆盖边界；没有已知消费者时必须用明确的空边界声明说明检索范围，不能省略该字段。影响传播交由 `dev-orch` 沿失效矩阵处理。技术设计受影响时，由 `dev-dsn` 复审相关设计并判断是否需要调整架构决策。通知未创建或未登记时，合入结果只能标为“文档已写入、传播待完成”，不得宣称下游已失效或已恢复。

发布映射使用 `release-rule-mapping` 记录，固定放在 `.rules/releases/<release-id>.json`。最小内容如下：

```json
{
  "protocol_version": "DEV-SUITE-8.1",
  "id": "RELMAP-001",
  "type": "release-rule-mapping",
  "version": 1,
  "status": "Confirmed",
  "release": "release-v1",
  "channel": "stable",
  "scope": ["all-customers"],
  "rule_commit": "<40-or-64-character-lowercase-git-sha>",
  "rule_scope": ["RULE-017@v1"],
  "release_evidence": ["REL-EVD-001@v1"],
  "updated_at": "2026-01-01T00:00:00+08:00"
}
```

`rule_commit` 必须是规则仓库中真实存在的完整不可变小写提交，不接受 `HEAD`、分支、标签或省略引用。外部权威规则源可替代 `rule_commit` 使用 `external_snapshot: {system, locator, digest}`；二者互斥，`digest` 为 `sha256:` 加 64 位小写十六进制。校验器只检查外部快照声明结构与映射冲突，不读取或认证快照；线上查询必须独立取得快照并验证其内容摘要、范围和发布依据，无法验证时标为未确认。`Confirmed` 映射的 `release_evidence` 必须引用项目发布依据；没有发布依据的后补关联使用 `status: Unconfirmed` 并允许空 `release_evidence`，查询时不得冒充已确认线上口径。Git 提交须直接指向 commit 对象，不能传入可解引用的标签对象。scope 每项表示独立生效对象的精确标识。同一 release/channel 下任一对象重叠时，规则提交或外部快照、规则范围、发布依据和状态必须一致。别名、层级和通配范围先按项目政策展开为互斥标识，无法确定时报告歧义。相同对象允许完全一致的幂等重复映射；规则提交或外部快照、规则范围、证据或状态不一致时必须停止并交回发布责任方，不能静默覆盖。核对多个映射时从套件根目录运行以下命令。用实际项目路径替换占位符，工具自动枚举正式映射。

```text
python dev-spec/scripts/validate_release_mappings.py --repository <目标项目根目录>
```

已有 OpenSpec 项目沿用项目现有的同步和归档流程。将 OpenSpec 规格和变更记录作为来源引用；正式需求和验证引用绑定规则位置与版本。外部项目工具缺失时仍可查询与预览，待其工作流完成后再确认合入状态。

## 示例

`.rules/capabilities/order/rules.md` 中的 `RULE-017` 关联[普通订单超时关闭示例](#普通订单超时关闭示例)中的关闭与保留分支（`AC-031`、`AC-032`）。变更先形成 `RULEINC-001@v1`；`GATE-021@v1` 绑定同一 `candidate`、`base` 和 `entry_scope` 并引用了 `EVD-044@v1`。联合校验通过并从索引回读两条分支后，`.rules/changes/ARCH-2026-042.md` 记录从 30 分钟调整至 15 分钟，链接 `RULEINC-001@v1`、业务确认、基准 Git 提交和结果文件位置；随后 `Prepared HOF` 通知相关设计与测试复审。`.rules/releases/release-v1.json` 指向旧规则提交，记录渠道、启用范围和发布依据，因此即使旧标签没有规则文件，`release-v1` 仍可按映射查询为 30 分钟；未发布的开发候选按候选规则版本查询为 15 分钟。临时 `CHG-PENDING-001` 不直接充当文件名，而是记录为 `ARCH-2026-042` 的别名；平行会话产生相同临时编号时不会覆盖既有记录。预售规则已确认时引用对应条目 `RULE-023`；尚未确认时在索引标记缺口并保留候选来源。

## 逐条确认需求来源

开发变更进入 ReadyForMerge 或复核 Merged 时，按业务责任方确认的需求版本维护 confirmation.rule_sources。每个版本化规则对应至少一个版本化需求或项目外部权威需求引用，所有引用必须出现在 sources，所有 REQ 均须绑定，RULE 来源须与 entry_scope 完全一致。外部来源按实际权威系统核对，不能用测试、证据或流程编号替代。仅校验结构无法鉴别外部来源真伪。验收映射沿用 rule_acceptance。待确认的业务决定不得作为正式依据。

旧档案保持只读，允许查阅并标明追溯缺口。旧候选缺少映射或需要重新合入时，从业务确认依据核实逐条关系，建立新版本并重核验收、门禁和影响通知，不从 sources 自动推定确认，不改写旧记录。存量补录仍按 baseline 的权威版本与证据契约执行。
