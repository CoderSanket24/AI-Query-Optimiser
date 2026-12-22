import { useState } from 'react'
import { describePair, filterPairs } from './jobResults'
import './JobBenchmark.css'

const statements = import.meta.glob('../../ai_engine/benchmarks/job/queries/*.sql', {
  query: '?raw', import: 'default', eager: true,
})
const sqlById = Object.fromEntries(Object.entries(statements).map(([path, sql]) =>
  [path.split('/').pop().replace(/\.sql$/, ''), sql.trim()]))
const [data] = Object.values(import.meta.glob('../../ai_engine/eval/results/job_final.json', {
  import: 'default', eager: true,
}))
const rows = data?.pairs?.map(describePair) ?? []
const overall = data?.groups?.All
const plans = ['PPO', 'Search', 'Cardinality', 'Default']
const outcomes = ['Faster', 'Similar', 'Slower', 'Default', 'Unverified']
const changed = rows.filter(row => row.optimized.applied)
const suspended = rows.filter(row => row.optimized.suspended)
const counts = Object.fromEntries(outcomes.map(label => [label, rows.filter(row => row.outcome === label).length]))
const seconds = ms => (ms / 1000).toFixed(1) + ' s'
const milliseconds = run => run.status === 'ok'
  ? run.client_ms.toLocaleString('en-US', { maximumFractionDigits: 1 })
  : run.status.replaceAll('_', ' ')

function Workload() {
  const { postgres, optimized } = overall
  const max = Math.max(postgres.total_ms, optimized.total_ms)
  const delta = (optimized.total_ms / postgres.total_ms - 1) * 100
  const [low, high] = data.template_interval
  return <section className="section job-overview">
    <div className="job-comparison">
      <p className="eyebrow">END-TO-END CLIENT TIME</p>
      <h3>Time across {overall.n} matching pairs</h3>
      <div className="job-bars">
        {[[postgres, 'PostgreSQL'], [optimized, 'Optimizer']].map(([stats, label]) =>
          <div key={label}>
            <span>{label}</span>
            <div className="job-track"><i style={{ width: `${stats.total_ms / max * 100}%` }} /></div>
            <b>{seconds(stats.total_ms)}</b>
          </div>)}
      </div>
      <p className="job-caption">The optimizer took <strong>{Math.abs(delta).toFixed(1)}% {delta <= 0 ? 'less' : 'more'} time</strong> in total, including plan selection, fetching and feedback.</p>
    </div>
    <div className="job-numbers">
      <div><small>Identical output</small><strong>{overall.n} / {rows.length}</strong><span>{rows.length - overall.n} excluded from timings</span></div>
      <div><small>Alternative plans</small><strong>{changed.length}</strong><span>{suspended.length} suspended after use</span></div>
      <div><small>Geometric mean</small><strong>{overall.gm.toFixed(3)}×</strong><span>95% interval {low.toFixed(2)}–{high.toFixed(2)}×</span></div>
    </div>
  </section>
}

function Breakdown() {
  return <section className="section job-breakdown">
    <div className="section-heading"><h3>Latency by plan</h3><span className="data-badge">Matched pairs only</span></div>
    <div className="table-scroll">
      <table className="data-table job-table">
        <thead><tr><th>Executed plan</th><th>Pairs</th><th>PG median</th><th>Optimizer median</th><th>PG p95</th><th>Optimizer p95</th><th>GM ratio</th></tr></thead>
        <tbody>{['All', ...plans].filter(plan => data.groups[plan]).map(plan => {
          const { n, postgres, optimized, gm } = data.groups[plan]
          return <tr key={plan}><th scope="row">{plan}</th><td>{n}</td>
            {[postgres.median_ms, optimized.median_ms, postgres.p95_ms, optimized.p95_ms].map((value, index) =>
              <td key={index}>{Math.round(value).toLocaleString('en-US')} ms</td>)}
            <td>{gm.toFixed(3)}×</td></tr>
        })}</tbody>
      </table>
    </div>
    <p className="job-caption">PG is the unhinted baseline. A ratio above 1× favors the optimizer. Default means both requests used PostgreSQL’s own plan. Changes in that group can reflect caching or overhead.</p>
      {data.template_interval[0] <= 1 && data.template_interval[1] >= 1 && <p className="job-caption">
        <strong>The interval includes 1×.</strong> This run does not establish a consistent speedup.
        The geometric mean was {data.groups.postgres_first.gm.toFixed(3)}× for PostgreSQL-first pairs and {data.groups.optimized_first.gm.toFixed(3)}× for optimizer-first pairs.
      </p>}
    <details className="job-method">
      <summary>How to interpret this run</summary>
      <p>One pair per query ran through the same local HTTP proxy, alternating the first path. Each timer ended after JSON decoding. Matching requires the same columns, types, values and order. Failed, different or capped results are excluded from paired statistics.</p>
      <p>Total time weights long queries more heavily. The geometric mean gives each log ratio equal weight. The 95% interval resamples whole JOB templates 10,000 times. It cannot establish repeatability or performance on unseen queries.</p>
      <p>PPO means the model order ran directly. Search uses a previously measured alternative. Cardinality uses a measured row-estimate correction. The guard can suspend a slow or failed plan for future requests.</p>
    </details>
  </section>
}

function QueryTable({ openQuery, busy }) {
  const [search, setSearch] = useState('')
  const [plan, setPlan] = useState('')
  const [outcome, setOutcome] = useState('')
  const visible = filterPairs(rows, search, plan, outcome)
  const clear = () => { setSearch(''); setPlan(''); setOutcome('') }
  return <section className="section job-explorer">
    <div className="section-heading">
      <div><p className="eyebrow">SAVED REQUESTS</p><h3>Explore individual queries</h3></div>
      <span className="data-badge" role="status">{visible.length} of {rows.length} queries</span>
    </div>
    <div className="job-controls">
      <label>Query ID<input type="search" placeholder="e.g. 11a" value={search} onChange={e => setSearch(e.target.value)} /></label>
      <label>Plan<select value={plan} onChange={e => setPlan(e.target.value)}>
        <option value="">All plans</option>{plans.map(item => <option key={item}>{item}</option>)}
      </select></label>
      <div className="job-outcomes" role="group" aria-label="Outcome across all queries">
        {outcomes.map(label => <button key={label} aria-pressed={outcome === label}
          onClick={() => setOutcome(value => value === label ? '' : label)}>
          {label} <b>{counts[label]}</b>
        </button>)}
      </div>
      <button className="secondary-btn" onClick={clear} disabled={!search && !plan && !outcome}>Clear filters</button>
    </div>
    <p className="job-caption">Outcome counts cover all queries. Only matching alternatives receive a timing verdict. Similar means within 5% of PostgreSQL. Times are in milliseconds. Open SQL loads the query without executing it.</p>
    {busy && <p role="status">Wait for the live query to finish before opening another.</p>}
    <div className="table-scroll job-scroller" key={JSON.stringify([search, plan, outcome])}>
      <table className="data-table job-table">
        <thead><tr><th>JOB</th><th>Plan</th><th>PostgreSQL</th><th>Optimizer</th><th>Selection</th><th>Output</th><th>Outcome</th><th>Live runner</th></tr></thead>
        <tbody>{visible.map(row => <tr key={row.id}>
          <th scope="row">{row.id}</th>
          <td>{row.plan}{row.optimized.suspended && <small>Suspended</small>}</td>
          <td>{milliseconds(row.postgres)}</td>
          <td>{milliseconds(row.optimized)}</td>
          <td>{row.optimized.selection_ms?.toFixed(1) ?? '—'}</td>
          <td>{row.result}</td>
          <td><span className={`job-outcome job-${row.outcome.toLowerCase()}`}>{row.outcome}{row.saving != null && row.outcome !== 'Similar' ? ` · ${Math.abs(row.saving).toFixed(1)}%` : ''}</span></td>
          <td><button className="job-open" aria-label={`Open SQL for JOB ${row.id}`} disabled={busy || !sqlById[row.id]} onClick={() => openQuery(row.id, sqlById[row.id])}>Open SQL ↗</button></td>
        </tr>)}
        {!visible.length && <tr><td colSpan={8}>No queries match these filters. Try a different query ID or clear the filters.</td></tr>}
        </tbody>
      </table>
    </div>
  </section>
}

export default function JobBenchmark(props) {
  if (!overall || rows.length !== 113 || !data.finished_utc) {
    return <p className="notice-card notice-warning">The saved 113-query report is unavailable. Restore the release data or run the final evaluation. Live queries remain available.</p>
  }
  return <>
    <Workload />
    <Breakdown />
    <QueryTable {...props} />
  </>
}
