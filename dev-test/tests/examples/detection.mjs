import { readFileSync } from 'node:fs'
import { isDeepStrictEqual } from 'node:util'

function summarize(rows, include = row => row.active) {
  const groups = new Map()
  for (const row of rows) {
    if (include(row)) groups.set(row.group, (groups.get(row.group) ?? 0) + row.units)
  }
  return Array.from(groups, ([group, total]) => ({ group, total }))
}

const candidates = {
  correct: summarize,
  ascending: rows => summarize(rows).sort((a, b) => a.group < b.group ? -1 : 1),
  descending: rows => summarize(rows).sort((a, b) => a.group > b.group ? -1 : 1),
  positive_only: rows => summarize(rows, row => row.active && row.units > 0),
  ignore_filter: rows => summarize(rows, () => true)
}

const cases = JSON.parse(readFileSync(0, 'utf8'))
for (const { rows } of cases) {
  if (!Array.isArray(rows) || !rows.every(row => typeof row.group === 'string' &&
    typeof row.active === 'boolean' && Number.isSafeInteger(row.units))) {
    throw new Error('Invalid group, active or units')
  }
}
const failures = {}
for (const [name, candidate] of Object.entries(candidates)) {
  failures[name] = []
  cases.forEach(({ rows, expected }, i) => {
    if (!isDeepStrictEqual(candidate(rows), expected)) failures[name].push(i + 1)
  })
}
console.log(JSON.stringify(failures))
