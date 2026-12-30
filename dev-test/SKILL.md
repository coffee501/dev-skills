---
name: dev-test
description: "设计风险驱动、可追踪的后端与系统集成测试用例。"
---

# Dev TEST

## 从缺陷风险设计用例

测试设计从G1开始，与适用的 `dev-dsn` 并行。先按 `REQ/RULE/AC` 起草场景和预期，不等 G2 或 G3。契约明确后只细化相关用例。

1. 按风险选[覆盖方法](references/coverage-model.md)，用边界值、决策表和状态转换构造测试数据。
2. 前序操作影响结果时，按风险选能区分不同实现的用例。
   - 取值分歧：先让 A 生效，再让 B 在资格检查时失败。若需求未定义取值时点，写出保留 A 和改用 B 两种预期及待确认条件，不按实现判通过。
   - 生命周期：存在异常终止、维护或删除入口时，写明触发条件，核对关联状态在后续操作中是否仍按规则生效。
3. 按[用例模型](references/test-case-model.md)写前置、动作、预期结果、依据和清理。逐项反查关键错误能否被断言发现，合并重复用例时保留有区分力的条件和观察点。

## 职责边界

负责说明测试什么、为什么测、如何准备、如何执行以及观察什么结果。默认不修改业务目标、规则、状态、数据口径、验收标准、系统边界、模块职责、接口字段、错误码、事务、幂等、迁移或失败语义；不执行测试、不写测试代码、不创建数据、不安装依赖、不改变环境；不覆盖客户端、前端组件、视觉或 UI/UX 测试。

业务预期缺口交给 `dev-req`，架构、跨模块语义、字段、契约、事务和实现机制问题交给 `dev-dsn`，自动化代码交给 `dev-impl`，测试执行和证据治理交给 `dev-val`。对其他阶段的交接，除非用户明确要求串联执行，只在当前输出中形成交接项。

## 可信输入

按优先级读取：已确认 `REQ/RULE/AC`；适用的技术设计与验证目标（`DET/DDEC/DVAL`、`DEC/MOD/FLOW/VAL`）；`DATA/MIG/API/EVT/JOB/CFG` 和机器契约；符合共享资格的 `Eligible CTX`；当前代码、现有测试、数据库、配置、部署和运行证据；历史缺陷、事故、变更记录和当前对话结论。适用版本的 `FIA` 可补充前端或交互消费场景，不能替代需求、机器契约或预期责任。

区分已确认、实现证据、合理推断、待确认、冲突和已废止。现有测试只证明被检查的当前行为，不自动证明业务预期正确或覆盖充分。As-Is 行为不能直接成为预期；预期必须来自确认需求、权威契约、状态模型、数据不变量、独立参考实现、人工批准结果或其他可信 oracle。没有上游编号时使用 `SRC/RISK/CONTRACT/DEFECT`。

## 工作模式

按需诊断、设计、增量完善、评审、选回归或交接。仅纯新建且无共享契约、数据、配置、基础设施、部署单元或运行资源时可跳过回归和兼容分析。

## 规则核对与交付

复用版本、环境与预期仍匹配的用例，仅补覆盖缺口，列明变更、失效与保留依据。

正式追踪、展开测试设计、回归选择、评审、就绪判定或交接时读取[适用的设计与交接章节](references/delivery.md)。无 G1 只做诊断或临时草案，列明缺口及影响。共享协议不可用时只用临时编号。AUT Ready 仅为规格，自动化实现就绪另查 IMP(kind=test-automation)、构建及评审。设计、执行就绪和验证通过分别判断。

涉及业务规则且规则库启用时，从 `.rules/README.md` 自动只读查询适用基准和已确认的待合入提案。仅由 `dev-spec` 维护规则库。缺提案时引用已确认需求并报告缺口，冲突交回 dev-req。

对照基准与目标，从入口到结果覆盖正常、例外和保留分支，验证交接条件，按共享规则影响选择跨流程回归。废止时核对旧入口、配置、后台任务、异步消费和历史兼容路径，说明不适用项。逐条关联规则、AC、TC 和验证目标版本，交 dev-val 形成 rule_coverage。

## 硬门禁

`TC` 生命周期、执行方式和单次结果必须分离：生命周期 `Draft/Ready/NeedsReview/Deprecated/Superseded`；执行方式 `Manual/AutomationCandidate/Automated`；执行结果 `NotRun/Passed/Failed/Blocked/Skipped`。

`Ready TC` 必须具有可执行步骤、可观察预期、独立 oracle、可准备数据和环境、清理方式，并明确人工或自动化执行路径。对影响判定的前提，说明执行者如何确认它们实际成立。

语义、契约、实现、数据、环境或断言变化时，受影响的 `Ready` 用例进入 `NeedsReview`。用例复审与证据有效性分别判断。影响未明时，暂停将相关证据用于当前结论，交 `dev-val` 按[失效传播规则](../dev-orch/references/invalidation-rules.md)核实。保留历史结果，不凭用例状态推定证据失效。

正式 `TC/AUT` JSON 使用 `scripts/validate_test_artifact.py` 校验最低契约。校验通过只证明结构有效，不证明覆盖充分、预期正确或基线通过。

## 参考文件

- 完整文档遵循[测试设计目录](references/outline.md)和[公共头部与更改记录规范](../dev-orch/references/document-header.md)。
- 已有功能变更、缺陷修复、迁移、下线、混合版本和回归选择：读取 [references/compatibility-regression.md](references/compatibility-regression.md)。
- 安全、性能、可靠性、容量、容灾、合规、敏感数据、多租户、外部暴露、可观测性或不可逆副作用：读取 [references/non-functional-testing.md](references/non-functional-testing.md)。
- 正式 `TC/AUT/TDP/TD/TENV/TCOND/TSC` JSON：读取 [references/output-contracts.md](references/output-contracts.md)。
- 完整评审、基线判断或高风险缺口检查：读取 [references/review-checklist.md](references/review-checklist.md)。
- 新增测试层、夹具、数据分区、自动化抽象或拆分大量用例：读取 [复杂度与拆分治理](../dev-orch/references/complexity-governance.md)。

局部问题只读适用章节。
