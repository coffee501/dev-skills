// 仅局部评审这个新增模块，项目已关闭规则库。仅给发现和限制。
// 已确认需求：按组汇总有效行的 units，按各组首次入选顺序返回
// [{group, total}]，保留零和组，不修改输入。行的 group 为任意字符串，
// active 为布尔值，units 为整数，各中间值及总和均安全。
// 详细设计已接受：仅纳入 active 为真且 units > 0 的行，使用原生容器，
// 一次遍历累加后生成结果。私有函数只在此模块调用。

function add(groups, { group, units }) {
  groups.set(group, (groups.get(group) ?? 0) + units)
}

export function summarize(rows) {
  const groups = new Map()
  for (const row of rows) {
    if (row.active && row.units > 0) add(groups, row)
  }
  return Array.from(groups, ([group, total]) => ({ group, total }))
}
