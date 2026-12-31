# 借用服务技术指南

## 复用资格判断

[V2 实现](../v2.py) 的 first_loan 和 extension 均将渠道、余额交给 eligible，分别将布尔结果交给 [V1 回执处理](../v1.py) 的 borrow 和 renew。接入其他渠道前先核对实现支持范围，未知渠道会抛出 ValueError。具体业务要求查[资格规则](../.rules/capabilities/eligibility/rules.md)，按目标版本核对，不能沿用旧实现的边界值。

回执处理函数单独支持空结果，普通数值调用没有产生空回执的路径。batch_import 直接交给 external_service.submit，未经过上述本地判断。外部如何处理尚未核实。
