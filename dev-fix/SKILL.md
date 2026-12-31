---
name: dev-fix
description: "诊断 Bug、复现异常、定位根因并协调修复与回归，持续更新缺陷分析与修复报告。"
---

# 缺陷分析与修复

目标是恢复需求与适用设计规定的行为，保住原有正确路径。按[报告规则](references/report-contract.md)复用同一缺陷记录。简单问题可用当前答复作为简报，需要持续跟踪时参考[报告模板](templates/fix-report.md)。返回当前结论、证据或报告位置，以及影响判断的缺口和后续责任方。

## 独立入口与调度

直接调用 `$dev-fix` 即可。只分析、只提方案或只汇总时独立完成后停止，不修改产品或启动修复。只汇总时直接核实已有证据。要求修复时按[协作规则](references/collaboration.md)由主会话自动续接 dev-orch，不要求用户重新调用。若已是分派任务，只返回本专业结果，禁止嵌套调度。

## 执行

按任务目标使用已有证据。根因、范围和预期已确认时直接核对交接条件，不重跑整套诊断。

1. 确定目标、授权、版本与停止条件。按[分类与分流](references/defect-classification.md)核对需求、验收条件、适用详细设计与契约，明确应发生、禁止发生和须保持的行为。依据不足时先查事实。
2. 按[复现](references/reproduction.md)保留原始触发条件和错误效果，比较失败与正常样本。沿实际路径[定位根因](references/root-cause-analysis.md)，按需选读[专项诊断](references/diagnostic-patterns.md)。区分亲测、已有证据与推演。证据不足时指出最能区分原因的下一项观察，避免猜测修改。
3. [排查影响](references/impact-analysis.md)，仅分析到此为止。要求方案或修复时，说明[修复位置与理由](references/fix-strategy.md)、保持项和能暴露错误的回归条件。沿用已有测试或原始证据。
4. 核对实际改动是否消除根因，按[复测与关闭](references/regression-verification.md)分别判断原问题和关联回归，更新同一报告。复测发现原有现状或技术说明失实时，复用实施反馈，按[知识反馈](../dev-orch/references/rule-reconciliation.md)补充遗漏。共享协议不可用时保留本地引用、时间、来源、风险和范围，不宣称正式 HOF 或门禁通过。
