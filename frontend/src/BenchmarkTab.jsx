import { useState } from 'react'
import { explainabilityChecks, liveAb, nestedEvaluation } from './benchmarkData'
import JobBenchmark from './JobBenchmark'

const fmt = (n, digits = 4) => Number(n).toFixed(digits)

function SpeedupFigure() {
  const min = 0.6
  const max = 1.4
  const left = 245
  const right = 760
  const x = value => left + ((value - min) / (max - min)) * (right - left)
  const series = [
    { label: 'Randomized live A/B · B2', value: liveAb.speedup, ci: liveAb.templateCi, color: '#15803d' },
    {
      label: 'Nested held-out · policy + guard',
      value: nestedEvaluation.methods[0].speedup,
      ci: nestedEvaluation.methods[0].templateCi,
      color: '#0f766e',
    },
  ]
  return (
    <div className="speedup-figure">
      <svg viewBox="0 0 820 230" role="img" aria-label="Geometric mean speedup and template-bootstrap confidence intervals">
        {[0.6, 0.8, 1.0, 1.2, 1.4].map(tick => (
          <g key={tick}>
            <line x1={x(tick)} x2={x(tick)} y1="22" y2="182" stroke={tick === 1 ? '#334155' : '#dbe7e1'} strokeDasharray={tick === 1 ? '5 4' : '2 4'} />
            <text x={x(tick)} y="207" textAnchor="middle" className="plot-tick">{tick.toFixed(1)}×</text>
          </g>
        ))}
        <text x={x(1)} y="16" textAnchor="middle" className="plot-parity">parity</text>
        {series.map((row, i) => {
          const y = 66 + i * 72
          return (
            <g key={row.label}>
              <text x="8" y={y + 4} className="plot-label">{row.label}</text>
              <line x1={x(row.ci[0])} x2={x(row.ci[1])} y1={y} y2={y} stroke={row.color} strokeWidth="5" strokeLinecap="round" />
              <line x1={x(row.ci[0])} x2={x(row.ci[0])} y1={y - 9} y2={y + 9} stroke={row.color} strokeWidth="2" />
              <line x1={x(row.ci[1])} x2={x(row.ci[1])} y1={y - 9} y2={y + 9} stroke={row.color} strokeWidth="2" />
              <circle cx={x(row.value)} cy={y} r="7" fill={row.color} stroke="white" strokeWidth="2" />
              <text x={Math.min(x(row.ci[1]) + 12, 765)} y={y - 13} className="plot-value">{fmt(row.value, 3)}×</text>
            </g>
          )
        })}
      </svg>
      <p className="chart-caption">Dots are geometric means; bars are template-cluster bootstrap 95% intervals. The vertical line marks no speedup.</p>
    </div>
  )
}

function WinTieLoss() {
  const total = liveAb.wins + liveAb.ties + liveAb.losses
  const segments = [
    { label: 'Wins', count: liveAb.wins, className: 'w-t-l-win' },
    { label: 'Ties', count: liveAb.ties, className: 'w-t-l-tie' },
    { label: 'Losses', count: liveAb.losses, className: 'w-t-l-loss' },
  ]
  return (
    <div className="w-t-l">
      <div className="w-t-l-bar" aria-label={`${liveAb.wins} wins, ${liveAb.ties} ties, ${liveAb.losses} losses`}>
        {segments.map(s => <div key={s.label} className={s.className} style={{ width: `${(s.count / total) * 100}%` }} />)}
      </div>
      <div className="w-t-l-legend">
        {segments.map(s => <span key={s.label}><i className={s.className} />{s.label} <b>{s.count}</b></span>)}
      </div>
      <p className="chart-caption">Noise-aware classification across {total} paired queries.</p>
    </div>
  )
}

function ExplainabilityEvidence() {
  const maximum = Math.max(...explainabilityChecks.features.map(item => Math.abs(item.value)))
  const cf = explainabilityChecks.counterfactual
  return (
    <section className="section">
      <div className="section-heading">
        <div>
          <p className="eyebrow">OFFLINE XAI CHECKS</p>
          <h2>Why did the model prefer this join order?</h2>
        </div>
        <span className="data-badge">Saved analysis</span>
      </div>
      <p className="muted-copy">The live query view shows attention weights. These saved checks add feature attribution, stability, and a counterfactual example for a fixed evaluation state.</p>
      <div className="xai-evidence-grid">
        <div className="xai-feature-list">
          <h3>Feature-group Shapley ranking</h3>
          {explainabilityChecks.features.map(item => (
            <div className="xai-feature" key={item.name}>
              <div className="xai-feature-label"><span>{item.name}</span><b>{fmt(item.value, 3)}</b></div>
              <div className="xai-track"><span style={{ width: `${(Math.abs(item.value) / maximum) * 100}%` }} /></div>
            </div>
          ))}
        </div>
        <div className="xai-side-cards">
          <div className="mini-stat"><span>GradientShap rank stability</span><b>{fmt(explainabilityChecks.gradientShapRankStability, 3)}</b><small>Mean pairwise Spearman across 20 seeds</small></div>
          <div className="mini-stat"><span>State-perturbation stability</span><b>{fmt(explainabilityChecks.statePerturbationRankStability, 3)}</b><small>Mean pairwise rank correlation across 20 perturbations</small></div>
          <div className="counterfactual-card">
            <span className="eyebrow">COUNTERFACTUAL EXAMPLE</span>
            <p><code>{cf.from}</code> <span aria-hidden="true">→</span> <code>{cf.to}</code></p>
            <small>{cf.feature}: {fmt(cf.before, 3)} → {fmt(cf.after, 3)} in the saved sample state.</small>
          </div>
        </div>
      </div>
      <p className="source-note">Source: {explainabilityChecks.source}. Attribution values and counterfactual are offline examples, not measurements from the current query.</p>
    </section>
  )
}

export default function BenchmarkTab({ openQuery, busy }) {
  const [showJob, setShowJob] = useState(true)
  return (
    <div className="page-stack">
      <section className="page-intro">
        <div>
          <p className="eyebrow">SAVED EVALUATIONS</p>
          <h2>{showJob ? 'Join Order Benchmark' : 'Earlier experiments'}</h2>
          <p>{showJob
            ? 'One pair per query across 33 IMDb templates. Each path includes the same local proxy, SQL validation and database read.'
            : 'The earlier experiments use separate workloads and timing methods. Compare results within each study.'}</p>
        </div>
        <span className="data-badge">Saved results · independent of this session</span>
      </section>
      <div className="benchmark-switch" role="group" aria-label="Benchmark experiment">
        <button aria-pressed={showJob} onClick={() => setShowJob(true)}>JOB · 113 queries</button>
        <button aria-pressed={!showJob} onClick={() => setShowJob(false)}>Earlier studies · 56 queries</button>
      </div>
      {showJob ? <JobBenchmark openQuery={openQuery} busy={busy} /> : <EarlierStudies />}
    </div>
  )
}

function EarlierStudies() {
  const methods = nestedEvaluation.methods
  return (
    <div className="page-stack">
      <div className="notice-card notice-neutral">
        Values above 1.0× favor the evaluated method. Both confidence intervals below include 1.0×, so these studies do not establish a consistent overall speedup.
      </div>

      <section className="section">
        <div className="section-heading">
          <div>
            <p className="eyebrow">PRIMARY COMPARISON</p>
            <h2>Speedup with uncertainty</h2>
          </div>
          <span className="data-badge">56-query experiments</span>
        </div>
        <SpeedupFigure />
        <div className="comparison-cards">
          <article className="comparison-card">
            <span>{liveAb.title}</span>
            <b>{fmt(liveAb.speedup, 3)}×</b>
            <p>{liveAb.queries} queries · {liveAb.templates} templates · {liveAb.blocks} randomized A/B–B/A blocks</p>
            <small>Query-bootstrap CI {fmt(liveAb.queryCi[0], 3)}–{fmt(liveAb.queryCi[1], 3)}× · template CI {fmt(liveAb.templateCi[0], 3)}–{fmt(liveAb.templateCi[1], 3)}×</small>
          </article>
          <article className="comparison-card">
            <span>{nestedEvaluation.title}</span>
            <b>{fmt(methods[0].speedup, 3)}×</b>
            <p>{nestedEvaluation.queries} held-out queries · table sets excluded from fold training</p>
            <small>Query-bootstrap CI {fmt(methods[0].queryCi[0], 3)}–{fmt(methods[0].queryCi[1], 3)}× · template CI {fmt(methods[0].templateCi[0], 3)}–{fmt(methods[0].templateCi[1], 3)}×</small>
          </article>
        </div>
      </section>

      <section className="benchmark-grid">
        <div className="section">
          <p className="eyebrow">LIVE A/B OUTCOME</p>
          <h2>Noise-aware wins, ties, and losses</h2>
          <WinTieLoss />
          <p className="source-note">The tie band accounts for measured default-plan variability.</p>
        </div>
        <div className="section">
          <p className="eyebrow">HELD-OUT METHODS</p>
          <h2>Nested evaluation</h2>
          <div className="table-scroll">
            <table className="data-table">
              <thead><tr><th>Method</th><th>GM</th><th>Template CI</th><th>W/T/L</th></tr></thead>
              <tbody>{methods.map(method => (
                <tr key={method.name}>
                  <td>{method.name}</td><td>{fmt(method.speedup, 3)}×</td>
                  <td>{fmt(method.templateCi[0], 3)}–{fmt(method.templateCi[1], 3)}</td>
                  <td>{method.wins}/{method.ties}/{method.losses}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <p className="source-note">Worst slowdown: {methods[0].worstSlowdown.toFixed(2)}× for the guarded policy in this held-out set.</p>
        </div>
      </section>

      <ExplainabilityEvidence />
      <p className="source-note">Sources: {liveAb.source} · {nestedEvaluation.source}. The reports use different evaluation protocols; interpret each result with its own experiment label.</p>
    </div>
  )
}
