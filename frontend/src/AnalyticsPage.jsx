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
  fetchAnomalyStatus,
  fetchCarbonSummary,
  fetchHistory,
  fetchImprovement,
  fetchPpoStats,
  fetchSummary,
} from './api/api'
import { number } from './format'

const timing = (value) => value == null || !Number.isFinite(Number(value)) || Number(value) < 0
  ? '—'
  : `${Number(value).toFixed(2)} ms`

function Metric({ label, value, detail, tone = '' }) {
  return <article className={`metric-card ${tone}`}><span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</article>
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

export default function AnalyticsPage() {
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
        <Metric label="Average latency" value={data.summary?.latency ? `${number(data.summary.latency.avg_ms, 1)} ms` : '—'} detail="Pool wait and JDBC time" tone="metric-teal" />
        <Metric label="Average reward" value={data.summary?.reward ? number(data.summary.reward.avg, 3) : '—'} detail="Per-query feedback reward" tone="metric-green" />
        <Metric label="Anomalies flagged" value={data.summary?.anomalous_queries ?? '—'} detail={data.summary?.anomaly_rate_pct != null ? `${data.summary.anomaly_rate_pct}% of session queries` : 'Isolation Forest feedback'} tone="metric-amber" />
        <Metric label="Session CO₂ estimate" value={data.carbon ? `${number(data.carbon.total_co2_grams, 5)} g` : '—'} detail={`${data.carbon?.total_queries ?? 0} completed reads including baselines`} tone="metric-green" />
        <Metric label="Session energy estimate" value={data.carbon ? `${number(data.carbon.total_energy_kwh, 8)} kWh` : '—'} detail={`Average ${number(data.carbon?.avg_co2_per_query_g, 5)} g CO₂/query`} tone="metric-teal" />
        <Metric label="Loaded PPO train steps" value={data.ppo?.train_steps?.toLocaleString() ?? '—'} detail={data.ppo ? (data.ppo.training_enabled ? 'Online updates enabled' : 'Online updates disabled for this run') : 'Model status'} />
        <Metric label="Replay buffer" value={data.ppo?.buffer_size ?? '—'} detail={`Forest samples this session: ${data.ppo?.forest_samples ?? '—'}`} />
      </div>

      <div className="chart-grid">
        <section className="section chart-card"><p className="eyebrow">REWARD</p><h2>Per-query reward trend</h2><p className="muted-copy">Rewards track feedback. The model status above shows whether training is enabled.</p>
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
