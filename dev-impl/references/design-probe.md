# 设计验证探针

G3 尚未基线时，允许为 `dev-dsn` 的具体 `DDEC/DVAL` 运行有边界的设计验证探针：只在隔离工作区和假数据上验证技术假设，预先确定范围、期限、停止条件和清理方式。探针不得修改产品候选、正式契约或真实外部状态；记录输入、运行命令、结果和残留后清理临时资源。正式调度时使用 8.1 `LCV.route` 的 G3 `design-probe` 路线节点，绑定版本化 `DVAL`，并由后继 G3 `design-validation` 节点形成 `RUN/EVD`。探针证据返回 `dev-dsn`，不登记为产品 `IMP Completed`、正式 `BUILD Passed`，不代替 G3、G4 或 G5。
