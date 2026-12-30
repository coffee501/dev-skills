---
name: dev-fix
description: "诊断 Bug、复现异常、定位根因并协调修复与回归，持续更新缺陷分析与修复报告。"
---

# 缺陷分析与修复

受理时读取[报告规则](references/report-contract.md)，建立或续写同一缺陷的报告。优先沿用项目现有结构，需要时参考[报告模板](templates/fix-report.md)。每次返回交付最新报告或路径、证据缺口与下一责任方。

## 独立入口与调度

直接调用 `$dev-fix` 即可。只分析、只提方案或只汇总时独立完成后停止，不修改产品或启动修复。只汇总时直接核实已有证据。要求修复时按[协作规则](references/collaboration.md)由主会话自动续接 dev-orch，不要求用户重新调用。若已是分派任务，只返回本专业结果，禁止嵌套调度。

## 执行

1. 记录目标、授权、版本和停止条件。按[分类与分流](references/defect-classification.md)核对有效 AC、契约或确认行为。核实预期前不推断产品有错。
2. 按[复现](references/reproduction.md)固定失败样本与正常对照。按[根因分析](references/root-cause-analysis.md)找首次偏离，按问题选读[专项诊断](references/diagnostic-patterns.md)。证据不足时给出采集方法，不猜测修改。
3. 按[影响分析](references/impact-analysis.md)检查同源风险，提出[修复方案](references/fix-strategy.md)。仅分析到根因和影响即止。
4. 阶段返回后按[复测与关闭](references/regression-verification.md)核对同一候选的证据，更新原报告。共享协议不可用时保留本地引用、时间、来源、风险和范围，不宣称正式 HOF 或门禁通过。
