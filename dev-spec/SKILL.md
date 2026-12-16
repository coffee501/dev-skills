---
name: dev-spec
description: 按业务能力维护项目 Git 中的业务规则库，查询指定版本的规则、预览或合入已确认的需求增量，并追溯规则历史。规则语义确认交给 dev-req。
---

# Dev SPEC

Git 候选就绪后、测试前，在业务仓库运行 dev-spec 的 `python <脚本目录>/prepare_rule_bundle.py --run-context increment.json context.json --path 模型文件 --path 测试文件`，逐一列出实际受测的已跟踪输入。按退出码判定，Git 警告留在 stderr，禁止将其合并进差异或提交号。核实实际环境后，直接复用 context.json 的 candidate、target、environment 作为 runs 中对应 RUN 的字段，文件路径另记 module。不要手填或改写 target。 影响通知仅将真实下游产物编号放入顶层 downstream_refs，省略 impact.invalidated 由工具生成。只有文字线索时用 Unknown，线索写入 unresolved 和未知边界，不编造编号。

发布映射（含模拟发布）必须通过 dev-spec 的 `python scripts/validate_release_mappings.py --repository <目标项目根目录> --write <release-id>` 写入。用标准输入传入 UTF-8 JSON（Python subprocess.run 可用 input=json.dumps(mapping).encode()），文件标识仅用字母数字和点、下划线、连字符，以字母数字开头，不带路径和扩展名。工具固定生成 `.rules/releases/<release-id>.json`，禁止在 changes 下暂存或复制映射。发布凭据和回查日志可留在变更目录。写入后不带文件参数执行 `python scripts/validate_release_mappings.py --repository <目标项目根目录>` 全库检查，从正式文件读取 rule_commit 回查；路径、冲突或回查失败不得报告完成。

候选绑定时，在确认依据和适用范围已核实后，用 dev-spec 的 `python scripts/prepare_rule_bundle.py --ready 已确认草稿.json increment.json` 生成新版本。草稿按 RULEINC 契约写 Draft，保留真实 confirmed_at，工具最后生成 updated_at。confirmation.scope 只列已确认的稳定编号（如 RULE-001、PLAN-MES@v1），逐项覆盖 entry_scope 中的 rule_id；描述文字放在范围说明中。不要自行扩展确认范围或覆盖既有文件。

## 自动维护

规则变更准备合入时，首次生成正式 EVD、GATE 和影响通知必须使用 dev-spec 的 `scripts/prepare_rule_bundle.py`，先读同一技能的 `references/prepare-bundle.md`。不要从测试模板直接写入正式文件。工具不通过时保留运行记录及失败原因，不得跳过校验、改变测试结果或缩小范围。非通过门禁仍按原验证流程记录。

默认启用，直接调用专业技能和经 dev-orch 编排使用同一流程。项目指令明确关闭自动维护时跳过。获准写入需求交付文档时，默认在该项目文档范围内初始化索引并维护提案。只读、仅查询、限定文件或权限不足时遵守原范围，返回差异和未写入原因。自动合入沿用已有规则库维护授权，不能从提案写权限推定正式合入权限。

1. **需求确认**。读取存储契约，固定在目标项目根目录创建或复用 `.rules/README.md`，按能力索引 `.rules/changes/<项目唯一变更标识>/proposal.md`。复用 CHG 或持久化项目唯一标识，按需求引用和稳定规则编号查找已有提案。记录需求版本、确认依据、基准、增删改前后差异、例外及验收场景。未确认部分单列，不写入正式规则。无实现候选时只保存提案，不伪造 RULEINC。重跑相同输入复用原记录，修订时保留历史并标明替代关系，旧验证不得沿用。无语义变化跳过，存量补录走独立契约。
2. **候选绑定**。核对提案仍与确认版本一致，具备不可变基准和真实实现候选后，在提案目录创建或复用对应版本的 `increment.json`，按下文校验 RULEINC。缺少输入时保留提案并报告缺口。候选、基准或条目范围变化时重新比对并生成新版本，保留原版本供追溯。
3. **验证后合入**。先查归档，已合入的同一版本返回原引用，不重复提交合入。仅在授权及下文联合校验条件满足后更新正文、索引和归档，复核并交接影响通知。失败或缺少证据时保留待合入内容并说明原因。取得真实发布依据后按授权维护发布映射。

在目标业务项目中维护可查询、可核对版本的业务规则库。业务责任方确认口径，`dev-req` 形成版本化 `REQ/RULE/AC` 或等效的已有权威条目，本 Skill 整理、索引、核对、合入和归档这些条目。`dev-biz` 发现存量规则，`dev-ctx` 提供实现或运行证据。证据冲突或业务含义需要改变时交回需求责任方。

使用前读取 [存储、版本和合并契约](references/rule-library.md)。

按项目已有授权和可访问的数据自动收集、比对需求、规则、发布记录、实现和运行证据，整理规则候选、差异、来源及覆盖边界。已有来源若能证明由相应业务责任方确认，且确认的版本、语义和范围仍适用，应继承确认并引用原始记录，不要求人重复确认。自动一致性检查和代码现状本身不能证明业务确认；依据缺失、无权、冲突或确认范围不能覆盖拟写入内容时，保留为待确认并交 `dev-req` 寻求责任方裁决，不阻塞已有确认且相互独立的范围。

先按实际语义区分三种工作：**存量补录**是记录已有规则，不宣称发生了产品变更；**规则变更**改变规则语义或适用范围，须核对相应候选和验证；**无语义文档修订**只调整错字、排版或失效链接，核对修订前后业务含义不变并保留差异。分类不能用来规避确认、证据和项目授权；无法判断语义是否变化时按待确认处理。

| 模式 | 输出与边界 |
| --- | --- |
| 查询与追溯 | 按能力、编号与适用版本找规格正文、确认依据、覆盖和历史；按不可变发布映射还原旧发布口径；只读。 |
| 补录或变更预览 | 给出基准、受影响条目、修改前后差异、覆盖变化、冲突与写入条件；只读。 |
| 合入与归档 | 用户请求或项目自动维护政策已授权目标范围时，合入确认过的条目，更新索引、记录变更并复核差异。 |

先确认目标仓库、规格源和基准版本。所有新建和更新的规则库文档固定写入项目根目录的 `.rules/`。已有外部规格或 OpenSpec 按不可变版本引用，不重复维护正文。仅在授权范围内初始化。工作区、开发候选和线上生效范围要明确区分。线上查询必须按发布依据选择不可变 `release-rule-mapping`，再用其 `rule_commit` 或 `external_snapshot` 与 `rule_scope` 还原；不得用默认分支、当前标签、候选内容或当前 HEAD 推断线上口径。无法定位版本时只报告能查证的范围。获得规则库写权限后，按授权新增或更新映射，并用 [发布映射校验器](scripts/validate_release_mappings.py) 核对 Git 提交存在性、外部快照声明结构和映射冲突；外部快照的存在性与内容须另外取得并验证摘要。

需要把`dev-req`确认的规则语义合入规则库时，由本 Skill 创建或更新 `RULEINC`（`rule-increment`）正式产物。`RULEINC` 只承载规则增量身份、不可变基准、候选、精确条目范围、确认依据、归档身份和生命周期，不取代 `RULE` 正文或业务确认。`dev-req` 提供确认后的完整规则文本与来源；本 Skill 分配并维护 `RULEINC` 的 `id/version/status`。规则变更合入前必须用 [增量校验器](scripts/validate_rule_increment.py) 同时核对 `RULEINC` 与对应版本化 `GATE`；只检查文字或只检查单个产物不能证明绑定成立。

存量补录需要业务确认与适用证据，可继承仍适用的可信确认和历史证据，不需人为构造新产品候选或新门禁；适用独立补录契约。实现变更只有在同一候选、同一规则增量版本、同一不可变基准及同一条目范围（逐字一致的 `rule_entry_scope`）上存在当前有效的 `Pass`，或存在项目质量政策明确授权且范围受限的例外时，才能合入。`GATE.rule_increment_ref`、`GATE.candidate`、`GATE.base` 和 `GATE.rule_entry_scope` 必须与 `RULEINC` 对应字段一致；`GATE.rule_version` 只表示门禁政策版本，不得替代业务规则版本。未授权的 `Fail`、`Blocked`、`Expired`、`NotAssessed`，以及候选、增量或验证范围变化后的旧结论均阻塞合入；基准变化同样阻塞。证据失效或范围变化时重新确认或重新验证。文档可以随候选先准备并参与评审，未满足条件时只作为待合入内容。线上生效由外部发布依据确认。

规则变更合入完成复核必须显式传入精确版本化 `--gate`；归档 `gate_ref` 和 `evidence_refs` 必须分别解析到该门禁及其证据集合。必须传入门禁引用的全部 `EVD` JSON，按精确 `id@version`、候选、环境和新鲜度复核。普通 8.x `GATE` 的目标集合允许顺序不同；rule-bound `GATE` 的 `rule_entry_scope` 和 `target_results` 顺序必须一致。

首次生成影响通知时，从 `RULEINC.entry_scope` 逐项构造 `HOF.inputs`，覆盖全部规则版本。整数版本 2 写作 `RULE-001@v2`，字符串版本 "1.3" 写作 `RULE-001@1.3`。新通知显式提供 `impact_assessment`，包含 `status` 及非空列表 `scope`、`basis`。有复评对象用 `NeedsReassessment` 并列出 `invalidated`；已核查且未发现影响用 `NoKnownImpact` 和空列表；依据不足用 `Unknown` 并说明未知边界。写入前用拟合入快照预检，写入后用实际文件复核，均按存储契约运行 `validate_rule_merge.py`。

合入后必须生成绑定已合入 `RULEINC` 的 `Prepared HOF` 或等价项目影响通知，列出受影响规则及替代版本、已知消费者、未被变更覆盖的行为和未知消费者边界，并交由 `dev-orch` 沿失效规则评估下游。通知可记录需要复评、已评估无已知影响或影响未知，并附评估范围和依据，不强造失效项。合入状态不得因影响通知未发送而写成已传播；状态服务或外部通知不可用时保留未发送记录并明确阻塞。重复合入已为 `Merged` 的历史增量不是幂等重试；它必须被拒绝并按历史记录定位。

复用已有 `CHG` 或项目可追溯记录。合入状态使用 `Draft → ReadyForMerge → Merged`；另有 `Blocked`、`Superseded` 和只用于冲突留痕的 `MergeConflict`。`ReadyForMerge` 只表示增量已具备送审结构，不表示门禁通过；规则变更只有增量校验器接受 `RULEINC` 与 `GATE` 的联合输入且所有合入条件成立时，才能写入 `Merged`；存量补录遵循独立补录契约。可独立运行；外置状态服务不可用时仍可查阅、预览及按授权写入文档变更供项目评审。有效的项目流程决定是否需要 [Promotion](../dev-orch/references/external-state-contract.md#promotion)。本 Skill 无权确认阶段门、关闭变更或确认生产发布，也不自动提交、推送或部署。
