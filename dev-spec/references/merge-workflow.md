# 规则合入、归档与发布映射

共享正文按事实核对。写入前后分别查询正式要求与已核实现状，防止把现状、缺口或尚未合入的提案写成正式约束。合入改变要求时，原先共用的实现证据只证明其核实版本和范围，不得自动转用于新口径。发布映射只覆盖已正式收录且有发布依据的范围，同文件中的现状不随之生效。

## 写入发布映射

发布映射（含模拟发布）必须通过 dev-spec 的 `python scripts/validate_release_mappings.py --repository <目标项目根目录> --write <release-id>` 写入。用标准输入传入 UTF-8 JSON（Python subprocess.run 可用 input=json.dumps(mapping).encode()），文件标识仅用字母数字和点、下划线、连字符，以字母数字开头，不带路径和扩展名。工具固定生成 `.rules/releases/<release-id>.json`，禁止在 changes 下暂存或复制映射。发布凭据和回查日志可留在变更目录。写入后不带文件参数执行 `python scripts/validate_release_mappings.py --repository <目标项目根目录>` 全库检查，按正式映射的来源回查。Git 来源核对 rule_commit，外部来源核对 external_snapshot 的系统、定位和实际内容摘要；路径、冲突或回查失败不得报告完成。

## 合入检查

对本次触及的[业务流程与规则](rule-library.md)做两次走查。开发变更用确认提案和基准，存量补录用对应历史版本的确认依据。无顺序的场景在写入前和回读时，按来源逐项核对适用条件、默认结果、例外和保持项，确认从索引可直接定位约束。按条件、结果和可追溯关系评审，等价的标题、段落、表格或排列方式均可接受。叙述顺序涉及业务先后或优先级时，必须核对其实际含义。脚本核对结构与证据绑定，无法判断自然语言正文有没有漏掉分支。

1. **写入前走查拟合入正文。** 对照基准、目标现行内容和确认范围，沿每个受影响入口读到结果。基准中的分支逐一核实为保留、修改或有依据地退出，再从确认场景反查新增路径能否到达。检查判断条件、例外、等待恢复、跨能力交接和共享规则使用处。保留路径的条件和结果须仍然成立。不同变更即使修改不同编号，也要检查同一路径有无冲突。目标有新改动时保留差异，重新核对基准和受影响的确认与验证。
2. **写入后从索引回读。** 同批更新流程正文、相关规则及使用处、索引与归档。由 `.rules/README.md` 重新打开实际写入的各处正文，外部来源核实对应快照。脱离提案顺读一次，再对照批准的预览逐项核对路径、结果、规则与验收引用，确认当前入口不再指向已废止的行为。归档 `result_locations` 定位改动的流程和规则，`diff_summary` 说明变更、保持和退出范围。实际回读通过后，才能将正式归档的 `guard_results.index` 记为 `Pass`。预检使用拟合入快照，不提前写入完成结论。

走查时按业务目标核对归属，检查同义名称下是否重复定义了同一判断。涉及跨流程联动时，从变更后的结果反查相关入口，确认同一对象在相同条件下的处理相容，或有明确的例外与优先依据。回读时应能从索引找到这些路径并看懂交接，无需翻查变更历史。

发现遗漏、断链、口径冲突或部分写入时，停止相关合入，不得宣称 `Merged`。记录断点和实际差异，语义未决交 `dev-req`，写入不完整按已批准预览修复并重新走查。独立的历史缺口保留边界和依据，不据此扩大本次范围。

### 联合校验与通知

规则变更准备合入时，首次生成正式 EVD、GATE 和影响通知必须使用 dev-spec 的 `scripts/prepare_rule_bundle.py`，先读同一技能的 `references/prepare-bundle.md`。不要从测试模板直接写入正式文件。工具不通过时保留运行记录及失败原因，不得跳过校验、改变测试结果或缩小范围。非通过门禁仍按原验证流程记录。

dev-req 提供已确认的业务路径、规则正文与来源。dev-spec 维护 RULEINC 的身份、版本、确认依据和归档，不能用增量替代业务确认。存量补录遵循独立契约，不造候选或门禁。开发变更按[存储契约](rule-library.md)用[增量校验器](../scripts/validate_rule_increment.py)联合校验 RULEINC、版本化 GATE 与证据。GATE.rule_version 是门禁政策版本。候选、增量、条目范围、基准、验证范围变化或证据过期后须重核或重验。未满足入口合入条件只保留待审内容，线上生效另查发布依据。

规则变更合入完成复核必须显式传入精确版本化 `--gate`；归档 `gate_ref` 和 `evidence_refs` 必须分别解析到该门禁及其证据集合。必须传入门禁引用的全部 `EVD` JSON，按精确 `id@version`、候选、环境和新鲜度复核。普通 8.x `GATE` 的目标集合允许顺序不同；rule-bound `GATE` 的 `rule_entry_scope` 和 `target_results` 顺序必须一致。

首次生成影响通知时，从 `RULEINC.entry_scope` 逐项构造 `HOF.inputs`，覆盖全部规则版本。整数版本 2 写作 `RULE-001@v2`，字符串版本 "1.3" 写作 `RULE-001@1.3`。新通知显式提供 `impact_assessment`，包含 `status` 及非空列表 `scope`、`basis`。有复评对象用 `NeedsReassessment` 并列出 `invalidated`；已核查且未发现影响用 `NoKnownImpact` 和空列表；依据不足用 `Unknown` 并说明未知边界。写入前用拟合入快照预检，写入后用实际文件复核，均按存储契约运行 `validate_rule_merge.py`。

沿用原草稿复核 Prepared HOF 或等价通知。用 `impact_assessment.scope` 和 `basis` 定位受影响的流程及依据，用 `preserved_behavior` 说明保留行为。核实已合入增量、规则及替代版本、已知消费者和未知边界。交 dev-orch 登记传播，不可用时保留未发送记录并报告阻塞。已 Merged 的历史增量禁止再次合入，按归档定位。

复用 CHG 或等价项目记录。遵循存储契约 Draft → ReadyForMerge → Merged 及 Blocked、Superseded、MergeConflict 分支。状态服务不可用时仍可查阅、预览或按授权写入评审文档。按项目政策选择 [Promotion](../../dev-orch/references/external-state-contract.md#promotion)。
