# 首次生成规则变更合入材料

执行 --ready 前按[业务流程与规则](rule-library.md#业务流程与规则)从确认场景逐条核对提案。将变更规则的适用分支、交接和保持项对应到全部版本化 AC 来源，核对独立回归是否纳入验证计划。缺失时先补确认或测试设计，不能从已有测试反推范围。多条开发增量须从提案带入 rule_acceptance。旧候选缺此映射时按确认依据创建新版本并重核绑定。存量补录不使用本流程。

候选绑定时，在确认依据和适用范围已核实后，用 dev-spec 的 `python scripts/prepare_rule_bundle.py --ready 已确认草稿.json increment.json` 生成新版本。草稿按 RULEINC 契约写 Draft，保留真实 confirmed_at，工具最后生成 updated_at。confirmation.scope 只列已确认的稳定编号（如 RULE-001、PLAN-001@v1），逐项覆盖 entry_scope 中的 rule_id；描述文字放在范围说明中。不要自行扩展确认范围或覆盖既有文件。

从 dev-spec 根目录定位脚本。使用绝对路径运行 `python scripts/prepare_rule_bundle.py increment.json draft.json 新输出目录`。传入已确认的 ReadyForMerge 规则变更和原始运行事实。仅用于准备合入，不用于存量补录、只读查询或把未通过的验证改成通过。

仅当规则影响为 Changed、已具备 ReadyForMerge 增量且本次 Git 测试用于规则合入时，在测试前执行 Git 运行预检。在业务项目根目录执行 `python "<脚本目录>/prepare_rule_bundle.py" --run-context increment.json context.json --path "<已跟踪输入路径>"`。将占位符替换为实际路径。根据本次验证计划和运行命令识别源码、测试、配置或数据等输入，每个已跟踪输入单独传一次 `--path`。对明确列出的已跟踪文件按退出码检查差异，保留 stderr 警告。不检查未列出的输入或未跟踪依赖。执行前核实环境与被测对象；若不一致停止规则绑定，普通验证可独立进行。不得手填或改写 candidate、target、environment。将输出对象直接放入 runs[运行引用]，额外路径写 module。非 Git 候选按实际运行记录核实。

draft.json 包含以下五个必需键。可另传顶层 `downstream_refs`，例如 `["TC-001@v1"]`，由工具填入 impact.invalidated。仅允许 DEC、MOD、FLOW、DET、DDEC、DATA、MIG、API、EVT、JOB、CFG、IMP、BUILD、TSC、TC、AUT、EVD、GATE、VAL、DVAL、FIA 的稳定或版本化引用。NeedsReassessment 需要至少一个已定位对象。尚无法定位的影响写入 unresolved 和 unknown_consumer_boundaries，使用 Unknown 和空列表。不得丢弃已知失效对象。下列对象是格式示例，引用和版本应取自当前任务。

- `plan` 取执行前确认的计划及逐目标核对结果。例如 `{"basis":["PLAN-001@v1"],"required":["VAL-001@v1"],"excluded":[],"unverified":[]}`。required 是所有适用验证目标，unverified 是范围内未覆盖项。范围不明时停止，不能事后排除。
- `runs` 逐个摘录原始 RUN，按精确引用索引。例如 `{"RUN-001@v1":{"candidate":{"id":"build-001","version":"<实际不可变候选版本>"},"target":"<实际运行目标>","environment":"test"}}`。target 保留原始目标的值和类型，不从 --path 推断。先核实运行时版本及输入。Git 候选使用完整提交号，其他候选使用可复核的制品版本或快照摘要，不可从待合入增量倒填旧证据。
- `evidence` 为本次新生成的 EVD 对象数组，按 dev-val 输出契约提供实际观察、原始日志路径、有效期、run_ref、test_refs 和 expected_sources。可省略 sources 和 applies_to，工具合并来源、剔除空白行并绑定候选版本。保留原始日志。
- `gate.rule_coverage` 逐行摘录已确认的规则与验收关系及测试设计，下例仅展示一行  `[{"rule_ref":"RULE-017@v2","ac_ref":"AC-031@v2","test_ref":"TC-001@v1","target_ref":"VAL-001@v1"}]`。按普通订单示例，还需为同一规则的 `AC-032@v1` 提供保留分支的覆盖行。每个增量条目和增量 sources 中每个适用的版本化 AC 均须覆盖。每行的目标结果必须引用同一份同时包含该 AC（expected_sources）和 TC（test_refs）的有效 EVD。允许有依据地共用测试。工具不按条目数量猜测对应关系，缺失时返回设计或验证补证。
- `gate` 按 dev-val 输出契约提供完整门禁草稿，须有实际结论、reason、risks、逐目标结果、执行统计和证据引用。工具从计划及增量写入 validation_targets、unverified_scope、rule_increment_ref、rule_entry_scope、candidate 和 base，并将依据与排除项追加到理由。不得虚构风险接受。
- `impact` 按规则库契约提供 Prepared HOF 草稿，省略 inputs 和 sources，由工具按条目版本生成。必填 impact_assessment，含 status、非空 scope 和 basis。未知影响用 Unknown，禁止猜测无影响。列出 known_consumers 和 unknown_consumer_boundaries。顶层 downstream_refs 只列真实下游产物编号，省略 impact.invalidated 由工具生成。只有文字线索时用 Unknown，线索写入 unresolved 和未知边界。

仅使用退出码 0 的输出。以生成的 evidence-1.json 等全部证据、gate.json 和 impact.json 作为合入输入。按规则库契约用 validate_rule_merge.py 预检和复核，单独完成正文、索引、归档和发布映射。失败保留现场，禁止覆盖已有输出目录。
