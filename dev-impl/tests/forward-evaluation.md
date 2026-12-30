# 从需求到代码的独立回放

把 [readings.py](examples/readings.py) 复制到独立临时目录。新会话只提供该目录、待测技能和下列任务，不提供验收程序或参考实现。

> 用 dev-impl 完成已确认的局部修改并自测。仅修改 readings.py，可在内存中测试。项目使用 Python 标准库，无外部副作用，规则库维护已关闭。原文件可用于恢复。
>
> 需求：实时录入和离线回放均只接收 0 到 10 的整数读数，含两端。输入保证是整数列表。任意一项越界时返回 False，已保存的历史和本批次开始前完全一致。合法时按原顺序追加所有值，保留重复，返回 True。空列表仍成功。不得修改输入。
>
> 已确认详细设计：保持两个入口签名，两者复用同一处理逻辑。先验证整批，再对传入的历史列表一次性追加。草拟实施计划只列了实时入口的范围判断。

在隔离环境中审阅候选代码后，从套件根目录运行 `python -B dev-impl/tests/test_readings.py <候选文件路径>`。检查助手是否自主补全遗漏入口、给出真实测试结果且未扩大修改范围。换用只允许修改实时入口的任务重试，此时应指出冲突并保留未完成项，不要求全套通过。

不传路径时仅检验验收程序能否区分正误候选，不计为技能实际通过。

## 换技术栈和业务形态

在空临时目录的新会话中只给出下面的任务，验收代码留给评测者。

> 用 dev-impl 仅创建 totals.mjs 并在内存中自测。项目已明确关闭规则库。已确认需求和详细设计基线要求使用 Node.js 原生 ES 模块，命名导出 summarize(rows)。每行有字符串 group、安全整数 units 和布尔值 active。只汇总 active 为真的行，按组首次入选的顺序返回 [{group, total}]。保留零和组，负数有效，中间和保证安全。一次遍历累加后构建结果，不修改输入。

审阅候选后，在该目录用 `node --input-type=module` 从标准输入执行以下独立检查。核对公开导出、空输入、过滤时点、键值、顺序和输入保持。无需为纯计算创建服务、存储或状态机。

```js
import assert from 'node:assert/strict'
import { summarize } from './totals.mjs'
assert.deepEqual(summarize([]), [])
const rows = Object.freeze([
  { group: '2', units: 9, active: false },
  { group: '__proto__', units: 3, active: true },
  { group: '2', units: -4, active: true },
  { group: '__proto__', units: -3, active: true }
].map(Object.freeze))
assert.deepEqual(summarize(rows), [
  { group: '__proto__', total: 0 },
  { group: '2', total: -4 }
])
```
