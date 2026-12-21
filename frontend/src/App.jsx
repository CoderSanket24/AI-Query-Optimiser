import { useCallback, useEffect, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  executeQuery,
  fetchAnomalyStatus,
  fetchCarbonSummary,
  fetchHistory,
  fetchImprovement,
  fetchPpoStats,
  fetchSummary,
} from './api/api'
import BenchmarkTab from './BenchmarkTab'
import SecurityConsole from './SecurityConsole'
import QueryOutput from './QueryOutput'
import job11a from '../../ai_engine/benchmarks/job/queries/11a.sql?raw'
import job11c from '../../ai_engine/benchmarks/job/queries/11c.sql?raw'
import job2c from '../../ai_engine/benchmarks/job/queries/2c.sql?raw'
import job1a from '../../ai_engine/benchmarks/job/queries/1a.sql?raw'
import './App.css'

const NAV = ['Optimizer + XAI', 'Carbon & Analytics', 'Security & Audit', 'Benchmarks']
const PILL_CLASSES = ['pill-1', 'pill-2', 'pill-3', 'pill-4']
const GUARD_REASONS = {
  measured_faster: 'The proposed plan was faster in all four paired measurements. Both plans and the database statistics still match.',
  unprofiled: 'This query and join order have no saved measurements. PostgreSQL chose the plan.',
  unproven: 'The proposed plan did not qualify in calibration. PostgreSQL chose the plan.',
  profile_stale: 'The database settings, statistics or plans have changed. PostgreSQL chose the plan until it can be measured again.',
  profile_suspended: 'A previous execution failed or slowed down. PostgreSQL chose the plan.',
  cost_ratio_exceeded: 'The estimated cost exceeded the configured limit. PostgreSQL chose the plan.',
  error: 'The plan check failed. PostgreSQL chose the plan.',
  no_hint: 'The optimizer did not propose a hint.',
}
const SAMPLE_QUERIES = [
  { label: 'JOB 11a · PPO', detail: '8 tables · Measured policy order', query: job11a.trim() },
  {
    label: 'Movie titles & companies',
    detail: '3 tables · Up to 20 titles from Marvel or Warner Bros.',
    query: `SELECT DISTINCT t.title AS movie_name, t.production_year, cn.name AS production_company
FROM title t
JOIN movie_companies mc ON t.id = mc.movie_id
JOIN company_name cn ON mc.company_id = cn.id
WHERE t.production_year BETWEEN 2000 AND 2020
  AND t.kind_id = 1
  AND (cn.name ILIKE '%Marvel%' OR cn.name ILIKE '%Warner Bros%')
ORDER BY t.production_year, movie_name, production_company
LIMIT 20`,
  },
  { label: 'JOB 11c · Search', detail: '8 tables · Measured alternative order', query: job11c.trim() },
  { label: 'JOB 2c · Cardinality feedback', detail: '5 tables · Intermediate row correction', query: job2c.trim() },
  { label: 'JOB 1a · PostgreSQL', detail: '5 tables · No confirmed alternative', query: job1a.trim() },
  {
    label: 'T13-2 · 3 tables',
    detail: 'B2 A/B median · PostgreSQL 1,844.2 → PPO 601.3 ms · 3.07×',
    query: 'SELECT MIN(cn.name) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=2005 AND mc.company_type_id=2',
  },
  {
    label: 'T14-2 · 4 tables',
    detail: 'B2 A/B median · PostgreSQL 3,434.7 → PPO 1,023.6 ms · 3.36×',
    query: 'SELECT MIN(cn.name) FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=2005 AND mc.company_type_id=2',
  },
]

const number = (value, digits = 2) => Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : '—'
const timing = (value) => value == null || !Number.isFinite(Number(value)) || Number(value) < 0
  ? '—'
  : `${Number(value).toFixed(2)} ms`

function Metric({ label, value, detail, tone = '' }) {
  return <article className={`metric-card ${tone}`}><span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</article>
}

function QueryRunner() {
  const [sql, setSql] = useState(SAMPLE_QUERIES[0].query)
  const [result, setResult] = useState(null)
  const [baseline, setBaseline] = useState(null)
  const [lastFirst, setLastFirst] = useState(null)
  const [progress, setProgress] = useState('')
  const loading = Boolean(progress)
  const [error, setError] = useState('')

  const editQuery = value => {
    setSql(value)
    setResult(null)
    setBaseline(null)
    setError('')
  }

  const run = async compare => {
    editQuery(sql)
    const order = lastFirst === 'postgres' ? ['optimized', 'postgres'] : ['postgres', 'optimized']
    const modes = compare ? order : ['optimized']
    if (compare) setLastFirst(order[0])
    const runs = {}
    try {
      // Keep the two reads sequential so they do not compete for database resources.
      for (const [index, mode] of modes.entries()) {
        const name = mode === 'postgres' ? 'PostgreSQL baseline' : 'Guarded optimizer'
        setProgress(`${index + 1} of ${modes.length} · ${name} running…`)
        runs[mode] = await executeQuery(sql, mode)
      }
      setBaseline(runs.postgres ?? null)
      setResult(runs.optimized)
    }
    catch (err) { setError(err.message) }
    finally { setProgress('') }
  }

  const xai = result?.xai_explanation || {}
  const liveXai = result?.xai_details || {}
  const decisionSteps = liveXai.decision_steps || []
  const featureAttribution = liveXai.feature_attribution || {}
  const attentionMaximum = Math.max(1, ...Object.values(xai).map(Number))
  const chosenOrder = result?.chosen_order || []

  return (
    <div className="page-stack">
      <section className="page-intro">
        <div><p className="eyebrow">LIVE QUERY PIPELINE</p><h2>Optimize a join query</h2><p>Run a reviewed read-only query through the middleware, AI optimizer, plan guard, and PostgreSQL.</p></div>
        <span className="data-badge">Local demo · one backend</span>
      </section>

      <div className="runner-grid">
        <section className="section runner-left">
          <div><p className="eyebrow">INPUT</p><h2>SQL query</h2></div>
          <textarea className="query-input" aria-label="SQL query" readOnly={loading} value={sql} onChange={event => editQuery(event.target.value)} placeholder="Enter a read-only IMDb query…" />
          <div className="run-actions">
            <button className="primary-btn" onClick={() => run(false)} disabled={loading || !sql.trim()}>Run optimization</button>
            <button className="secondary-btn" onClick={() => run(true)} disabled={loading || !sql.trim()}>Compare with PostgreSQL</button>
          </div>
          <small className="source-note">Returns up to 100 rows. Compare runs the query twice. Both requests count toward CUSUM and the audit log.</small>
          {error && <div className="notice-card notice-error" role="alert">{error}</div>}
          <div className="sample-query-list">
            <span className="eyebrow">PREPARED EXAMPLES</span>
            <small className="source-note">JOB labels describe the measured plans. Each run checks the current database. B2 timings are from an earlier benchmark.</small>
            {SAMPLE_QUERIES.map(({ label, detail, query }) => <button className="sample-query" disabled={loading} key={label} onClick={() => editQuery(query)}><span className="sample-query-copy"><strong>{label}</strong><small>{detail}</small></span><span aria-hidden="true">↗</span></button>)}
          </div>
          <div className="pipeline-strip"><span>Middleware</span><i>→</i><span>PPO</span><i>→</i><span>Plan guard</span><i>→</i><span>PostgreSQL</span></div>
        </section>

        <section className="section result-panel">
          <div className="section-heading"><div><p className="eyebrow">OUTPUT</p><h2>Optimization result</h2></div>{result && <span className={result.hint_applied ? 'status-pill pill-positive' : 'status-pill'}>{result.hint_applied ? 'Hint applied' : 'Default plan used'}</span>}</div>
          {!result && !loading && <div className="empty-state">Run a query for rows, timings and an explanation of the chosen plan. Compare to check the same output against PostgreSQL.</div>}
          {loading && <div className="empty-state" role="status">{progress}</div>}
          {result && <>
            <QueryOutput result={result} baseline={baseline} first={lastFirst} />
            <div className="result-section">
              <div className="section-heading"><div><p className="eyebrow">JOIN ORDER</p><h3>Model proposal and guard</h3></div></div>
              <div className="order-pills">{chosenOrder.length ? chosenOrder.map((table, index) => <span className={`order-pill ${PILL_CLASSES[index % PILL_CLASSES.length]}`} key={`${table}-${index}`}>{index + 1}. {table}</span>) : <span className="muted-copy">No join order returned for this query.</span>}</div>
              <div className="decision-grid">
                <span>Hint applied <b>{result.hint_applied ? 'Yes' : 'No'}</b></span>
                <span>Plan source <b>{result.plan_source === 'search' ? 'Measured alternative' : result.hint_applied ? 'PPO' : 'PostgreSQL'}</b></span>
                <span>Estimated cost ratio <b>{result.cost_ratio == null ? '—' : number(result.cost_ratio, 3)}</b></span>
              </div>
              {result.plan_source === 'search' ? <>
                <p><b>{result.plan_method === 'cardinality' ? 'Scan order after cardinality feedback' : 'Executed join order'}</b> {result.executed_order.join(' → ')}</p>
                <p className="source-note">This alternative beat PostgreSQL in four paired measurements. The policy explanation below describes the original PPO proposal.</p>
              </> : GUARD_REASONS[result.guard_reason] && <p className="source-note">{GUARD_REASONS[result.guard_reason]}</p>}
              {result.profile_suspended && <p className="source-note">This execution triggered a fallback to PostgreSQL for future requests.</p>}
            </div>
            <div className="result-section live-explanation">
              <div className="section-heading"><div><p className="eyebrow">EXPLAINABLE AI · THIS QUERY</p><h3>Why the policy returned this order</h3></div><span className="data-badge">Live decision</span></div>
              {decisionSteps.length ? <div className="decision-steps">
                {decisionSteps.map(step => (
                  <article className="decision-step" key={step.position}>
                    <div className="decision-step-title"><b>{step.position}. {step.selected_table}</b><span>{number(step.selected_probability_pct, 1)}% policy weight</span></div>
                    <p>{step.eligibility_reason}</p>
                    {step.joins_to_prefix?.length > 0 && <p>Join connection to current prefix: <b>{step.joins_to_prefix.join(', ')}</b></p>}
                    <small>Eligible choices: {(step.eligible_tables || []).map(choice => `${choice.table} (${number(choice.probability_pct, 1)}%)`).join(' · ')}</small>
                  </article>
                ))}
              </div> : <p className="muted-copy">This response did not include the per-step policy explanation.</p>}
              {featureAttribution.effects?.length > 0 && <div className="live-feature-effects">
                <div className="section-heading"><div><p className="eyebrow">INPUT FEATURE EFFECTS</p><h4>Signals affecting the full order</h4></div><span className="data-badge">{featureAttribution.method}</span></div>
                <p className="source-note">Signed Integrated Gradients contributions to the order’s log probability, relative to equal per-feature values across this query’s tables. Positive supports this order; negative opposes it.</p>
                <div className="effect-list">{featureAttribution.effects.map((effect, index) => (
                  <div className="effect-row" key={`${effect.table}-${effect.feature}-${index}`}>
                    <span><b>{effect.table}</b> · {effect.feature.replaceAll('_', ' ')}</span>
                    <strong className={effect.direction === 'supports' ? 'effect-positive' : 'effect-negative'}>{effect.effect_log_probability > 0 ? '+' : ''}{number(effect.effect_log_probability, 5)}</strong>
                  </div>
                ))}</div>
                <small className="source-note">Full-order policy probability: {number(featureAttribution.order_probability_pct, 4)}% · equal-feature baseline: {number(featureAttribution.baseline_order_probability_pct, 4)}%</small>
              </div>}
              <p className="source-note">This explains the PPO policy’s proposed order. Policy probability is not a direct prediction of PostgreSQL runtime or proof that the order is fastest.</p>
            </div>
            <div className="result-section">
              <div className="section-heading"><div><p className="eyebrow">MODEL CONTEXT</p><h3>Table attention weights</h3></div><span className="data-badge">Model signal</span></div>
              {Object.keys(xai).length ? Object.entries(xai).sort((a, b) => Number(b[1]) - Number(a[1])).map(([table, score]) => (
                <div className="attention-row" key={table}><div><span>{table}</span><b>{number(score, 1)}%</b></div><div className="attention-track"><span style={{ width: `${Math.min(100, Math.max(0, (Number(score) / attentionMaximum) * 100))}%` }} /></div></div>
              )) : <p className="muted-copy">This query did not return attention weights.</p>}
              <p className="source-note">Attention is the model’s normalized internal table signal. Additional saved feature attribution and counterfactual checks are in Benchmarks.</p>
            </div>
            <div className="result-section carbon-inline">
              <div className="section-heading"><div><p className="eyebrow">CARBON ESTIMATE</p><h3>For this query</h3></div><span className="data-badge">Estimate</span></div>
              <div className="carbon-inline-metrics"><div><span>CO₂</span><b>{number(result.co2_grams, 5)} g</b></div><div><span>Energy</span><b>{number(result.energy_kwh, 8)} kWh</b></div><div><span>CPU portion</span><b>{number(result.cpu_energy_kwh, 8)} kWh</b></div><div><span>I/O portion</span><b>{number(result.io_energy_kwh, 8)} kWh</b></div></div>
              <p className="source-note">Estimated from execution time and database block reads using the configured server and grid factors.</p>
            </div>
            <details className="sql-details"><summary>View executed SQL and stage timings</summary><pre className="compact-pre">{result.executed_sql || result.optimized_query}</pre>{result.latency_breakdown_ms && <pre className="compact-pre">{JSON.stringify(result.latency_breakdown_ms, null, 2)}</pre>}</details>
          </>}
        </section>
      </div>
    </div>
  )
}

function HistoryTable({ records }) {
  return (
    <div className="table-scroll">
      <table className="data-table history-table">
        <thead><tr><th>ID</th><th>Tables</th><th>JDBC total</th><th>Wait</th><th>Reward</th><th>PPO step</th><th>Anomaly</th></tr></thead>
        <tbody>
          {[...records].reverse().slice(0, 12).map((record, index) => <tr key={`${record.query_id}-${index}`}>
            <td>{record.query_id ?? '—'}</td><td>{Array.isArray(record.tables) ? record.tables.join(', ') : '—'}</td>
            <td>{timing(record.exec_time_ms)}</td><td>{timing(record.wait_time_ms)}</td><td>{number(record.reward, 3)}</td><td>{record.ppo_step ?? '—'}</td>
            <td><span className={record.is_anomalous ? 'status-pill pill-alert' : 'status-pill pill-positive'}>{record.is_anomalous ? 'Flagged' : 'Normal'}</span></td>
          </tr>)}
          {records.length === 0 && <tr><td colSpan="7" className="empty-table">No queries recorded this session yet.</td></tr>}
        </tbody>
      </table>
    </div>
  )
}

function AnalyticsPage() {
  const [data, setData] = useState({ summary: null, improvement: null, ppo: null, carbon: null, history: null, forest: null })
  const [loading, setLoading] = useState(false)
  const [errors, setErrors] = useState([])

  const load = useCallback(async () => {
    setLoading(true); setErrors([])
    const requests = await Promise.allSettled([
      fetchSummary(), fetchImprovement(50), fetchPpoStats(), fetchCarbonSummary(), fetchHistory(), fetchAnomalyStatus(),
    ])
    const keys = ['summary', 'improvement', 'ppo', 'carbon', 'history', 'forest']
    const next = {}
    const failures = []
    requests.forEach((result, index) => {
      if (result.status === 'fulfilled') next[keys[index]] = result.value
      else { next[keys[index]] = null; failures.push(`${keys[index]}: ${result.reason.message}`) }
    })
    setData(next); setErrors(failures); setLoading(false)
  }, [])

  useEffect(() => { load() }, [load])
  const points = data.improvement?.points || []
  const records = data.history?.records || []
  const latency = data.summary?.latency || {}
  const latencyData = [['Minimum', latency.min_ms], ['Average', latency.avg_ms], ['Maximum', latency.max_ms]]
    .filter(([, value]) => Number.isFinite(Number(value))).map(([name, ms]) => ({ name, ms: Number(ms) }))

  return (
    <div className="page-stack">
      <section className="page-intro"><div><p className="eyebrow">LIVE SESSION DATA</p><h2>Carbon and analytics</h2><p>These values come from services running now and reset when the corresponding service restarts.</p></div><button className="secondary-btn" onClick={load} disabled={loading}>{loading ? 'Refreshing…' : 'Refresh all metrics'}</button></section>
      {errors.length > 0 && <div className="notice-card notice-warning">Some metrics could not be loaded: {errors.join(' · ')}</div>}

      <div className="metric-grid">
        <Metric label="Queries this session" value={data.summary?.total_queries ?? '—'} detail="AI feedback history" />
        <Metric label="Average latency" value={data.summary?.latency ? `${number(data.summary.latency.avg_ms, 1)} ms` : '—'} detail="Observed query latency" tone="metric-teal" />
        <Metric label="Average reward" value={data.summary?.reward ? number(data.summary.reward.avg, 3) : '—'} detail="Per-query feedback reward" tone="metric-green" />
        <Metric label="Anomalies flagged" value={data.summary?.anomalous_queries ?? '—'} detail={data.summary?.anomaly_rate_pct != null ? `${data.summary.anomaly_rate_pct}% of session queries` : 'Isolation Forest feedback'} tone="metric-amber" />
        <Metric label="Session CO₂ estimate" value={data.carbon ? `${number(data.carbon.total_co2_grams, 5)} g` : '—'} detail={`${data.carbon?.total_queries ?? 0} completed queries`} tone="metric-green" />
        <Metric label="Session energy estimate" value={data.carbon ? `${number(data.carbon.total_energy_kwh, 8)} kWh` : '—'} detail={`Average ${number(data.carbon?.avg_co2_per_query_g, 5)} g CO₂/query`} tone="metric-teal" />
        <Metric label="Loaded PPO train steps" value={data.ppo?.train_steps?.toLocaleString() ?? '—'} detail={data.ppo ? (data.ppo.training_enabled ? 'Online updates enabled' : 'Online updates disabled for this run') : 'Model status'} />
        <Metric label="Replay buffer" value={data.ppo?.buffer_size ?? '—'} detail={`Forest samples this session: ${data.ppo?.forest_samples ?? '—'}`} />
      </div>

      <div className="chart-grid">
        <section className="section chart-card"><p className="eyebrow">REWARD</p><h2>Per-query reward trend</h2><p className="muted-copy">A reward history view; it does not by itself prove online model updates.</p>
          {points.length > 0 ? <div className="chart-wrap"><ResponsiveContainer width="100%" height={250}><LineChart data={points} margin={{ top: 10, right: 18, left: 0, bottom: 8 }}><CartesianGrid strokeDasharray="3 3" stroke="#dfece5" /><XAxis dataKey="query_id" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} /><Tooltip /><Line type="monotone" dataKey="reward" name="Reward" stroke="#16834b" strokeWidth={2.5} dot={{ r: 3 }} /></LineChart></ResponsiveContainer></div> : <div className="empty-state small-empty">Run queries to populate this session chart.</div>}
        </section>
        <section className="section chart-card"><p className="eyebrow">LATENCY</p><h2>Observed session range</h2><p className="muted-copy">Min, average, and max from completed session history.</p>
          {latencyData.length && data.summary?.total_queries > 0 ? <div className="chart-wrap"><ResponsiveContainer width="100%" height={250}><BarChart data={latencyData} margin={{ top: 10, right: 10, left: 0, bottom: 8 }}><CartesianGrid strokeDasharray="3 3" stroke="#dfece5" /><XAxis dataKey="name" tick={{ fontSize: 11 }} /><YAxis unit=" ms" tick={{ fontSize: 11 }} /><Tooltip formatter={value => [`${number(value, 1)} ms`, 'Latency']} /><Bar dataKey="ms" fill="#299c71" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer></div> : <div className="empty-state small-empty">Latency chart appears after the first completed query.</div>}
        </section>
      </div>

      <section className="section"><div className="section-heading"><div><p className="eyebrow">QUERY HISTORY</p><h2>Recent execution and feedback</h2></div><span className="data-badge">{data.history?.total ?? 0} total</span></div><HistoryTable records={records} /></section>
      {data.forest && <p className="source-note">Isolation Forest status: {data.forest.is_fitted ? 'fitted' : 'not fitted'} · {data.forest.n_samples_trained} model samples · trained features: {(data.forest.feature_vector || []).join(', ')}.</p>}
    </div>
  )
}

export default function App() {
  const [activeTab, setActiveTab] = useState(0)
  return (
    <main className="app">
      <header className="app-header">
        <div><p className="eyebrow">RESEARCH DEMONSTRATION CONSOLE</p><h1>AI Query Optimizer</h1><p>Join-order optimization · carbon tracking · runtime security · audit integrity</p></div>
        <span className="live-indicator"><i />Local system</span>
      </header>
      <nav className="tabs" aria-label="Project demonstrations">
        {NAV.map((tab, index) => <button key={tab} className={`tab-btn ${activeTab === index ? 'active' : ''}`} onClick={() => setActiveTab(index)}>{tab}</button>)}
      </nav>
      {activeTab === 0 && <QueryRunner />}
      {activeTab === 1 && <AnalyticsPage />}
      {activeTab === 2 && <SecurityConsole />}
      {activeTab === 3 && <BenchmarkTab />}
      <footer className="app-footer">Live measurements are session-specific. Benchmark and XAI validation panels are labeled as saved offline analyses.</footer>
    </main>
  )
}
