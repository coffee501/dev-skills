# 开发变更的业务规则影响判定

规则库默认启用。每次开发变更按业务范围在已有需求、实现摘要和 REV 中记录判定、依据及适用版本。按范围拆开处理，不能用一个已核实模块覆盖另一模块。无需新建阶段、状态对象或项目文件。业务查询、设计探针、存量补录和只读说明不强制走开发交付流程。

按[业务约束的收录范围](../../dev-spec/references/rule-library.md#业务约束的收录范围)对照基准与目标。查询范围、默认值、匹配方式等已确认的业务行为变化，即使没有独立规则编号或流程变化，也判 Changed。涉及流程时，从受影响的入口沿分支核对执行顺序、交接条件、状态和业务结果。共享规则要反查其他使用路径。即使单项阈值不变，若原先可直接完成的业务改为必须先审批，也判 Changed。仅重排文档且有行为等价依据时判 Unchanged。路径衔接缺证时按 Unknown 处理。

| 判定 | 必要依据与动作 |
| --- | --- |
| Changed | 新增、修改、废止或适用范围变化。逐项对应规则、验收场景、实现位置及测试证据，检查遗漏和多实现。 |
| Unchanged | 引用基线和比较依据，说明为何行为等价。任务标题、空检索、没有提案均不足以证明。 |
| Unknown | 缺证、过期、范围不全或结论冲突。保留已知变化，技术事实交 dev-ctx，语义交 dev-req，补证后重判。 |
| Disabled | 仅凭覆盖当前项目与范围的明确关闭政策跳过规则库维护，记录政策引用。需求、实现正确性和评审照常检查。 |

同时按[存量规则核对](rule-reconciliation.md)检查触及范围。下文阻塞条件针对影响本次交付或影响不明的缺口，已确认无关的历史问题单列跟进。

## 交接与恢复

只查询、审计或预览不写入。仅重算门禁不触发合入，不重新执行测试；证据失效时报告重验要求。下列动作是检查点。先核对候选、不可变基准、确认依据、增量版本、条目范围、环境和证据有效期，已有有效结果不重复分派 dev-spec。缺失、冲突或失效才补办，不能只按任务名复用。每次用于合入的实际测试仍须运行前核对当次输入，不能复用上次预检。不能跳过独立评审或合入前后联合校验。合入沿用同一影响通知草稿，变更范围时重新评估版本。业务范围内复用已有证据索引，发现新路径仍须补查。

1. dev-req 比较确认前后的业务行为。Changed 在确认后自动交 dev-spec 维护提案。单技能执行时由 dev-orch 单独分派并核对实际提案位置、版本和范围，确认[变更与保留路径](../../dev-spec/references/rule-library.md#业务流程与规则)能对应到确认场景，再恢复依赖工作。无确认只预览。
2. dev-impl 逐项检查候选与基准的实际差异。Changed 缺少有效绑定时自动交 dev-spec 绑定精确增量。缺提案先补需求确认，不能按无变化处理。
3. dev-cr 独立复核实际行为，包括原判 Unchanged 的代码。发现漏项时将差异交回 dev-req 确认或要求 dev-impl 撤销越界实现，重核候选并复审，仅仍有规则变化时重新绑定。候选、范围或基线变化后，旧结论及受影响证据需按[失效规则](invalidation-rules.md)重核。
4. dev-val 分开报告普通验证、规则合入。缺口不阻塞已有授权的普通测试，不能把未绑定运行事后当作合入依据。Changed 在候选绑定、适用评审及有效验证满足后自动交 [dev-spec](../../dev-spec/SKILL.md) 联合校验与合入。dev-orch 按[合入检查](../../dev-spec/references/merge-workflow.md#合入检查)核实实际流程正文回读结果，再承接影响通知并核实传播结果。取得发布依据后再核对正式发布映射、全库校验和相应来源回查（Git 提交或外部快照内容摘要），拒绝 changes 下的临时映射，不等待未来发布才结束开发。
5. 未解决的 Unknown、漏项、绑定或合入失败、未完成的影响传播均须列明责任方与恢复条件，不能宣称整体交付完成。只读或单阶段任务交付本阶段结果和缺口即可，不扩大授权。恢复时复用有效提案和归档，避免重复合入。

## 跨阶段核对

汇总完整开发交付且需求、实现和评审都适用时，可用 `python dev-orch/scripts/check_rule_coordination.py` 从标准输入核对已有证据摘要。按同一候选和范围回查各阶段依据后再传入，前期提案无需预知候选。示例为已核实无变化的场景。

```json
{"candidate":"git:a","scope":"orders",
 "reconciliation":{"candidate":"git:a","scope":"orders","basis":"CTX-1@v1",
   "rules":["RULE-1@v1"],"behaviors":["refund:standard","refund:vip"],
   "checks":[
     {"rule":"RULE-1@v1","behavior":"refund:standard","existing_rule_assessment":"Aligned","basis":"TC-1@v1"},
     {"behavior":"refund:vip","existing_rule_assessment":"Missing","basis":"CTX-1@v1#vip","affects_current":false,"owner":"dev-req","follow_up":"HOF-1"}
   ]},
 "assessments":{
  "dev-req":{"candidate":"git:a","scope":"orders","impact":"Unchanged","basis":"REQ-1@v2"},
  "dev-impl":{"candidate":"git:a","scope":"orders","impact":"Unchanged","basis":"diff:a"},
  "dev-cr":{"candidate":"git:a","scope":"orders","impact":"Unchanged","basis":"REV-1@v1"}
}}
```

完整开发交付摘要的 reconciliation 按当前候选和范围回查变更前基准，basis 定位核对依据。rules、behaviors 分别摘自独立清单，checks 须覆盖两侧所有项目。同一行为不能同时列为已匹配和缺失，例外分支须用独立路径标识。Aligned 和 Drifted 须同时指出规则和行为，Missing 只列行为，Obsolete 至少列规则，Unknown 至少列待查的一侧。未解决项只有具备不影响本次的证据、显式 affects_current=false、owner 和 follow_up 时才不阻塞。输出 follow_ups 仍列出这些问题。确无业务路径时三张列表均为空并给出 not_applicable 理由，不能用空清单表示尚未调查。此摘要供协调脚本使用，单阶段工作无需创建文件。

Changed 还需 proposal、binding、merge、propagation 四项，各含相同 candidate、scope 和已核验成功的 basis 引用。以下字段从各自证据独立摘录，不从同一记录复制补齐。

- proposal、binding、merge 都提供相同的不可变 base（rule_library_version 加 repository 与完整 commit，或同一版本字段加已核实的 external_snapshot，按[增量契约](../../dev-spec/references/rule-library.md)二选一）及顺序一致的 entry_scope（每项为 rule_id、version、operation）。提案 basis 指向提案版本，提案阶段不要求预先取得增量编号。
- binding 和 merge 的 rule_increment_ref 与 basis 均使用同一精确增量引用，例如 `RULEINC-1@v1`。propagation 的 basis 指向已核实传播的通知，sources 从通知原文摘录并包含已合入的增量引用。仅有 Prepared 草稿不能作为传播完成依据。

Disabled 单独输入，例如 `{"project":"shop","scope":"orders","disabled_by":{"project":"shop","scope":"orders","source":"AGENTS.md","version":"v2"}}`。顶层为目标项目和范围，内层为政策覆盖对象、来源和版本。先查证原文明确关闭且版本有效，再按已覆盖范围填写。旧版单字符串、占位值或混入普通阶段记录均不接受。

退出码 1 指示待补项。空清单只能说明摘要通过检查，脚本不读取证据正文，不能证明规则语义完整、授权合入或确认门禁。阶段不适用时按路线记录依据，不能伪造引用。
