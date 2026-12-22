import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { describePair, filterPairs } from './jobResults.js'

const pair = (id, ms, source = 'ppo', method = 'leading') => ({
  id, result: 'matched',
  postgres: { client_ms: 100, status: 'ok' },
  optimized: { client_ms: ms, status: 'ok', source, method, applied: source !== 'postgres' },
})

test('the 5% band is inclusive and measured against PostgreSQL', () => {
  assert.equal(describePair(pair('1a', 95)).outcome, 'Similar')
  assert.equal(describePair(pair('1b', 105)).outcome, 'Similar')
  assert.equal(describePair(pair('1c', 94)).outcome, 'Faster')
  assert.equal(describePair(pair('1d', 106)).outcome, 'Slower')
})

test('a default plan, a failure or different rows cannot be called a win', () => {
  const fallback = describePair(pair('1a', 10, 'postgres', 'postgres'))
  assert.equal(fallback.outcome, 'Default')
  assert.equal(fallback.saving, null)
  for (const result of ['incomplete', 'different']) {
    const value = describePair({ ...pair('1a', 10), result })
    assert.equal(value.outcome, 'Unverified')
    assert.equal(value.saving, null)
  }
})

test('search and filters work together and preserve natural JOB ordering', () => {
  const raw = [pair('11a', 2), pair('2c', 80, 'search', 'cardinality'), pair('2b', 200, 'search')]
  const all = raw.map(describePair)
  assert.deepEqual(filterPairs(all, '', '', '').map(row => row.id), ['2b', '2c', '11a'])
  assert.deepEqual(filterPairs(all, ' 2C ', 'Cardinality', 'Faster').map(row => row.id), ['2c'])
  assert.equal(filterPairs(all, '', 'Search', 'Slower').length, 1)
  assert.equal(filterPairs(all, '', 'PPO', 'Slower').length, 0)
})

test('all 113 saved rows open the original JOB SQL and reconcile with the report', () => {
  const read = path => readFileSync(new URL('../../ai_engine/' + path, import.meta.url), 'utf8')
  const data = JSON.parse(read('eval/results/job_final.json'))
  const rows = data.pairs.map(describePair)
  assert.equal(new Set(rows.map(row => row.id)).size, 113)
  assert.equal(rows.length, 113)
  for (const row of rows) {
    const sql = read('benchmarks/job/queries/' + row.id + '.sql').replaceAll('\r\n', '\n').trim()
    assert.equal(createHash('sha256').update(sql).digest('hex'), row.sql_sha256)
  }
  assert.equal(rows.filter(row => row.outcome !== 'Unverified').length, data.groups.All.n)
  for (const plan of ['PPO', 'Search', 'Cardinality', 'Default']) {
    const subset = rows.filter(row => row.plan === plan && row.result === 'matched')
    assert.equal(subset.length, data.groups[plan].n)
    if (plan !== 'Default') {
      assert.deepEqual(['Faster', 'Similar', 'Slower'].map(s => subset.filter(row => row.outcome === s).length),
        data.groups[plan].outcomes)
    }
  }
})
