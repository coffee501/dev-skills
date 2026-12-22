---
name: dev-test
description: "设计风险驱动、可追踪的后端与系统集成测试用例。"
---

# Dev TEST

设计前核对[待确认事项](../dev-orch/references/pending-items.md)，标明缺口，建议不作预期。

复用版本、环境与预期仍匹配的用例，仅补覆盖缺口，列明变更、失效与保留依据。

正式追踪、展开测试设计、回归选择、评审、就绪判定或交接时读取[适用的设计与交接章节](references/delivery.md)。无 G1 只做诊断或临时草案，列明缺口及影响。共享协议不可用时只用临时编号。测试设计从G1开始。AUT Ready 仅为规格，自动化实现就绪另查 IMP(kind=test-automation)、构建及评审。设计、执行就绪和验证通过分别判断。

项目未关闭规则库且涉及业务规则时，按 `dev-spec` 自动只读查询 `.rules/README.md` 及其引用的适用基准和本次已确认的待合入提案。读取规则属于本阶段工作，不受跨技能串联限制，无需额外请求。仅由 `dev-spec` 维护规则库。本阶段负责按规则编号覆盖正常、例外及废止后的回归场景。为每个适用的规则版本列出对应的 AC、TC 和验证目标版本，交给 dev-val 形成 rule_coverage。废止时核对旧入口、配置、后台任务、异步消费和历史兼容路径，说明不适用项。区分目标行为与现行规则。缺少提案时引用已确认需求并报告缺口，冲突交回 dev-req。

将后端与系统集成的需求、设计和实现证据转化为可执行、可追踪的测试场景、用例、数据、环境和自动化规格。采用风险驱动覆盖，不预设行业模型、技术栈、测试框架或固定测试金字塔。

## 职责边界

负责说明测试什么、为什么测、如何准备、如何执行以及观察什么结果。默认不修改业务目标、规则、状态、数据口径、验收标准、系统边界、模块职责、接口字段、错误码、事务、幂等、迁移或失败语义；不执行测试、不写测试代码、不创建数据、不安装依赖、不改变环境；不覆盖客户端、前端组件、视觉或 UI/UX 测试。

语义缺口按责任交接：业务预期给 `dev-req`，架构和跨模块语义给 `dev-hld`，字段、契约、事务和实现机制给 `dev-lld`，自动化代码给 `dev-impl`，测试执行和证据治理给 `dev-val`。对其他阶段的交接，除非用户明确要求串联执行，只在当前输出中形成交接项。

## 可信输入

按优先级读取：已确认 `REQ/RULE/AC`；`DEC/MOD/FLOW/VAL` 与 `DET/DDEC/DVAL`；`DATA/MIG/API/EVT/JOB/CFG` 和机器契约；符合共享资格的 `Eligible CTX`；当前代码、现有测试、数据库、配置、部署和运行证据；历史缺陷、事故、变更记录和当前对话结论。有前端消费方时，`FIA` 可补充消费场景，不能替代需求、机器契约或预期责任。

区分已确认、实现证据、合理推断、待确认、冲突和已废止。现有测试只证明被检查的当前行为，不自动证明业务预期正确或覆盖充分。As-Is 行为不能直接成为预期；预期必须来自确认需求、权威契约、状态模型、数据不变量、独立参考实现、人工批准结果或其他可信 oracle。没有上游编号时使用 `SRC/RISK/CONTRACT/DEFECT`。

## 工作模式

选择最小充分模式：测试诊断、完整设计、增量完善、测试评审、回归选择、自动化交接、执行准备交接。识别新功能、已有功能变更、规则调整、缺陷修复、契约变更、系统集成、数据迁移、功能下线、架构迁移或非功能专项。只有纯新建且不共享契约、数据、配置、基础设施、部署单元或运行资源时，才跳过回归和兼容分析。

## 硬门禁

`TC` 生命周期、执行方式和单次结果必须分离：生命周期 `Draft/Ready/NeedsReview/Deprecated/Superseded`；执行方式 `Manual/AutomationCandidate/Automated`；执行结果 `NotRun/Passed/Failed/Blocked/Skipped`。

`Ready TC` 必须具有可执行步骤、可观察预期、独立 oracle、可准备数据和环境、清理方式，并明确人工或自动化执行路径。语义、契约、实现、数据、环境或断言变化时，受影响 `Ready` 用例进入 `NeedsReview`，旧执行证据失效。

正式 `TC/AUT` JSON 使用 `scripts/validate_test_artifact.py` 校验最低契约。校验通过只证明结构有效，不证明覆盖充分、预期正确或基线通过。

## 参考文件

- 完整设计或文档结构：读取 [references/outline.md](references/outline.md)。
- 场景、用例、数据、环境和 Ready 用例质量：读取 [references/test-case-model.md](references/test-case-model.md)。
- 状态、规则、边界、组合、覆盖矩阵和冗余控制：读取 [references/coverage-model.md](references/coverage-model.md)。
- 已有功能变更、缺陷修复、迁移、下线、混合版本和回归选择：读取 [references/compatibility-regression.md](references/compatibility-regression.md)。
- 安全、性能、可靠性、容量、容灾、合规、敏感数据、多租户、外部暴露、可观测性或不可逆副作用：读取 [references/non-functional-testing.md](references/non-functional-testing.md)。
- 正式 `TC/AUT/TDP/TD/TENV/TCOND/TSC` JSON：读取 [references/output-contracts.md](references/output-contracts.md)。
- 完整评审、基线判断或高风险缺口检查：读取 [references/review-checklist.md](references/review-checklist.md)。
- 新增测试层、夹具、数据分区、自动化抽象或拆分大量用例：读取 [复杂度与拆分治理](../dev-orch/references/complexity-governance.md)。

局部问题只读适用章节。
