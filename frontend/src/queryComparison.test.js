import test from 'node:test'
import assert from 'node:assert/strict'
import { compareRuns } from './queryComparison.js'

const data = { columns: [{ label: 'id', type: 'int8' }], rows: [['9007199254740993'], [null]], truncated: false }
const baseline = { query_status: 'ok', result_set: data, browser_ms: 40, jdbc_ms: 35, hint_applied: false }
const candidate = { ...structuredClone(baseline), browser_ms: 30, hint_applied: true }

test('reports actual browser savings or losses for equal ordered results', () => {
  assert.equal(compareRuns(baseline, candidate).savedMs, 10)
  assert.equal(compareRuns(baseline, { ...candidate, browser_ms: 50 }).savedMs, -10)
  assert.equal(compareRuns(baseline, { ...candidate, browser_ms: 40 }).savedMs, 0)
  const empty = { ...data, rows: [] }
  assert.equal(compareRuns({ ...baseline, result_set: empty }, { ...candidate, result_set: empty }).savedMs, 10)
})

test('withholds a winner on incomplete or unequal output, fallback, missing time or failure', () => {
  for (const [expected, change] of [
    ['fallback', { hint_applied: false }],
    ['failed', { query_status: 'failed' }],
    ['failed', { result_set: null }],
    ['failed', { browser_ms: null }],
    ['partial', { result_set: { ...data, truncated: true } }],
    ['different', { result_set: { ...data, columns: [] } }],
    ['different', { result_set: { ...data, rows: [...data.rows].reverse() } }],
    ['different', { result_set: { ...data, rows: [['9007199254740993'], ['NULL']] } }],
  ]) {
    assert.deepEqual(compareRuns(baseline, { ...candidate, ...change }), { state: expected })
  }
  assert.equal(compareRuns({ ...baseline, query_status: 'timeout' }, candidate).state, 'failed')
})
