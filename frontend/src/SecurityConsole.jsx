import { useCallback, useEffect, useState } from 'react'
import {
  executeQuery,
  fetchAnomalyStatus,
  fetchAuditSnapshot,
  fetchEngineHealth,
  fetchQueryMonitor,
  verifyAuditSnapshot,
} from './api/api'

const FIREWALL_PROBE = 'SELECT t.title FROM title t JOIN cast_info ci ON t.id=ci.movie_id WHERE t.production_year=1980 LIMIT 20'
const CUSUM_FAMILY = 'SELECT MIN(n.name) FROM cast_info ci JOIN name n ON ci.person_id=n.id WHERE ci.id ?'
const CUSUM_SEQUENCE = [
  { label: 'Baseline interval 1', bounds: '[2,000,000,000, 2,000,000,010)', lower: 2000000000, upper: 2000000010 },
  { label: 'Baseline interval 2', bounds: '[2,000,000,000, 2,000,000,010)', lower: 2000000000, upper: 2000000010 },
  { label: 'Unseen interval 1', bounds: '[2,000,000,100, 2,000,000,110)', lower: 2000000100, upper: 2000000110 },
  { label: 'Unseen interval 2', bounds: '[2,000,000,200, 2,000,000,210)', lower: 2000000200, upper: 2000000210 },
].map(step => ({
  ...step,
  sql: `SELECT MIN(n.name) FROM cast_info ci JOIN name n ON ci.person_id=n.id WHERE ci.id >= ${step.lower} AND ci.id < ${step.upper}`,
}))

function statusLabel(value) {
  return value ? 'Verified' : 'Not verified'
}

function checkpointOf(snapshot) {
  try { return JSON.parse(snapshot?.checkpoint || '{}') }
  catch { return {} }
}

function readRecord(value) {
  try { return JSON.parse(value) }
  catch { return { type: 'Unparsed event', data: value } }
}

function cusumDecision(profile, warmup) {
  if (!profile) return 'Waiting for monitor update'
  if (profile.alert) return 'Alert threshold crossed'
  if (profile.samples < warmup) return 'Learning baseline'
  return Number(profile.score || 0) > 0 ? 'Evidence accumulating' : 'No alert'
}

function hasPriorCusumEvidence(profile) {
  if (!profile) return false
  return Boolean(profile.alert)
    || Number(profile.score || 0) > 0
    || Number(profile.observedLow) < Number(profile.low)
    || Number(profile.observedHigh) > Number(profile.high)
}

function formatMilliseconds(value) {
  const milliseconds = Number(value)
  if (milliseconds === 0) return '<1 ms'
  if (milliseconds >= 60000) return `${Math.floor(milliseconds / 60000)} min ${(milliseconds % 60000 / 1000).toFixed(1)} s`
  if (milliseconds >= 1000) return `${(milliseconds / 1000).toFixed(2)} s`
  return `${milliseconds.toFixed(1)} ms`
}

function approvalBounds(profile) {
  const valid = (low, high) => Number.isInteger(low) && Number.isInteger(high)
    && low >= 0 && high >= low && high <= 2147483647
  const alertLow = Number(profile.alertLow)
  const alertHigh = Number(profile.alertHigh)
  if (profile.alert && valid(alertLow, alertHigh)) return { low: alertLow, high: alertHigh }

  const observedLow = Number(profile.observedLow)
  const observedHigh = Number(profile.observedHigh)
  if (valid(observedLow, observedHigh)
      && (observedLow < Number(profile.low) || observedHigh > Number(profile.high))) {
    return { low: observedLow, high: observedHigh }
  }
  return { low: Number(profile.low), high: Number(profile.high) }
}

function ApprovalForm({ profile, submit, busy }) {
  const bounds = approvalBounds(profile)
  const [low, setLow] = useState(bounds.low)
  const [high, setHigh] = useState(bounds.high)
  const [expiry, setExpiry] = useState(1)
  return (
    <form className="monitor-profile" onSubmit={event => {
      event.preventDefault()
      submit(profile.id, {
        low: Number(low),
        high: Number(high),
        expiresAt: Date.now() + Number(expiry) * 3600000,
        dayOfMonth: 0,
        hourUtc: 0,
        durationHours: 24,
      })
    }}>
      <div className="monitor-profile-head">
        <div><span className={profile.alert ? 'state-dot state-alert' : 'state-dot'} />{profile.alert ? 'CUSUM alert' : 'Query profile'}</div>
        <span>Score {Number(profile.score || 0).toFixed(2)}</span>
      </div>
      <p className="profile-family">{profile.family}</p>
      <p className="muted-copy">Learned baseline {profile.low}–{profile.high} · {profile.samples} observations</p>
      <p className="approval-note">The approval range is taken from the query that crossed the CUSUM threshold.</p>
      <div className="approval-controls">
        <label>Approve from<input required type="number" min="0" max="2147483647" value={low} onChange={e => setLow(e.target.value)} /></label>
        <label>Approve through<input required type="number" min={low} max="2147483647" value={high} onChange={e => setHigh(e.target.value)} /></label>
        <label>Expires in hours<input required type="number" min="1" max="8784" value={expiry} onChange={e => setExpiry(e.target.value)} /></label>
      </div>
      <button className="secondary-btn" disabled={busy} type="submit">Approve this range</button>
      {profile.approvals?.map((approval, index) => (
        <p className="approval-note" key={index}>Approved {approval.low}–{approval.high} until {new Date(approval.expiresAt).toLocaleString()}</p>
      ))}
    </form>
  )
}

export default function SecurityConsole() {
  const [token, setToken] = useState('')
  const [forest, setForest] = useState(null)
  const [engine, setEngine] = useState(null)
  const [monitor, setMonitor] = useState(null)
  const [snapshot, setSnapshot] = useState(null)
  const [trusted, setTrusted] = useState(null)
  const [loading, setLoading] = useState(false)
  const [pageError, setPageError] = useState('')
  const [firewallResult, setFirewallResult] = useState(null)
  const [scenario, setScenario] = useState(null)
  const [auditCheck, setAuditCheck] = useState(null)
  const [tamperCheck, setTamperCheck] = useState(null)

  const loadPublicStatus = useCallback(async () => {
    const [forestResult, engineResult] = await Promise.allSettled([fetchAnomalyStatus(), fetchEngineHealth()])
    if (forestResult.status === 'fulfilled') setForest(forestResult.value)
    if (engineResult.status === 'fulfilled') setEngine(engineResult.value)
  }, [])

  useEffect(() => { loadPublicStatus() }, [loadPublicStatus])

  const loadProtectedStatus = async (event) => {
    event?.preventDefault()
    if (!token.trim()) return
    setLoading(true); setPageError('')
    try {
      const [monitorData, auditData] = await Promise.all([
        fetchQueryMonitor(token),
        fetchAuditSnapshot(token),
      ])
      setMonitor(monitorData)
      setSnapshot(auditData)
      setTrusted(current => !current || ((current.records?.length || 0) < 3 && (auditData.records?.length || 0) >= 3) ? auditData : current)
      setAuditCheck(null)
      setTamperCheck(null)
    } catch (error) {
      setPageError(error.message)
    } finally { setLoading(false) }
  }

  const refreshAudit = async () => {
    setLoading(true); setPageError('')
    try {
      const data = await fetchAuditSnapshot(token)
      setSnapshot(data)
      setTrusted(current => !current || ((current.records?.length || 0) < 3 && (data.records?.length || 0) >= 3) ? data : current)
      setAuditCheck(null)
      setTamperCheck(null)
    } catch (error) { setPageError(error.message) }
    finally { setLoading(false) }
  }

  const approve = async (id, approval) => {
    setLoading(true); setPageError('')
    try {
      const response = await fetch(`/api/security/query-monitor/${encodeURIComponent(id)}/approvals`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify(approval),
      })
      if (!response.ok) throw new Error(`Approval request failed (${response.status})`)
      await loadProtectedStatus()
    } catch (error) { setPageError(error.message) }
    finally { setLoading(false) }
  }

  const runFirewallProbe = async () => {
    setFirewallResult({ state: 'running' })
    try {
      const response = await fetch('/api/query/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: FIREWALL_PROBE }),
      })
      const detail = await response.text()
      setFirewallResult({ blocked: !response.ok, status: response.status, detail })
    } catch (error) {
      setFirewallResult({ error: error.message })
    }
  }

  const runCusumSequence = async () => {
    setScenario({ state: 'checking', completed: 0, activeIndex: 0, steps: [] })
    let initialStatus
    try {
      initialStatus = await fetchQueryMonitor(token)
      setMonitor(initialStatus)
    } catch (error) {
      setScenario({ state: 'error', completed: 0, activeIndex: 0, steps: [], error: error.message })
      return
    }
    const existingProfile = (initialStatus.profiles || []).find(item => item.family === CUSUM_FAMILY)
    if (hasPriorCusumEvidence(existingProfile)) {
      setScenario({
        state: 'blocked', completed: 0, activeIndex: 0, steps: [],
        message: 'This query profile already recorded out-of-baseline evidence. Start a fresh guide-demo session to replay the score progression.',
      })
      return
    }
    setScenario({
      state: 'running', completed: 0, activeIndex: 0,
      steps: CUSUM_SEQUENCE.map(step => ({ ...step, state: 'queued', profile: null, latencyMs: null, middlewareMs: null, requestMs: null })),
    })
    let activeIndex = 0
    const updateStep = (index, patch) => setScenario(current => {
      if (!current) return current
      const steps = [...current.steps]
      steps[index] = { ...steps[index], ...patch }
      return { ...current, steps }
    })
    const refreshDemoProgress = async index => {
      const status = await fetchQueryMonitor(token)
      setMonitor(status)
      const profile = (status.profiles || []).find(item => item.family === CUSUM_FAMILY)
      if (profile) updateStep(index, { profile, warmup: status.warmup, threshold: status.threshold })
    }
    try {
      setMonitor(initialStatus)
      for (let index = 0; index < CUSUM_SEQUENCE.length; index++) {
        activeIndex = index
        const step = CUSUM_SEQUENCE[index]
        updateStep(index, { state: 'running' })
        setScenario(current => ({ ...current, activeIndex: index, completed: index }))

        // The monitor decision is recorded before query planning/execution. Poll its
        // protected status while the read-only SQL request is still in progress.
        let settled = false
        const requestStarted = performance.now()
        const pending = executeQuery(step.sql).then(
          response => { settled = true; return { response, requestMs: performance.now() - requestStarted } },
          error => { settled = true; return { error } },
        )
        while (!settled) {
          try { await refreshDemoProgress(index) } catch { /* keep the SQL request running */ }
          if (!settled) await new Promise(resolve => setTimeout(resolve, 700))
        }
        const outcome = await pending
        if (outcome.error) throw outcome.error
        const response = outcome.response
        if (response.query_status !== 'ok') throw new Error('The database could not complete the CUSUM query.')
        await refreshDemoProgress(index)
        updateStep(index, {
          state: 'done',
          latencyMs: response.latency_ms ?? null,
          middlewareMs: response.latency_breakdown_ms?.total_ms ?? null,
          requestMs: outcome.requestMs,
        })
        setScenario(current => ({ ...current, completed: index + 1 }))
      }
      const currentSnapshot = await fetchAuditSnapshot(token)
      setSnapshot(currentSnapshot)
      setTrusted(current => !current || ((current.records?.length || 0) < 3 && (currentSnapshot.records?.length || 0) >= 3) ? currentSnapshot : current)
      setScenario(current => ({ ...current, state: 'done', completed: CUSUM_SEQUENCE.length }))
    } catch (error) {
      setScenario(current => ({
        ...current,
        state: 'error',
        error: error.message,
        steps: (current.steps || []).map((step, index) => index === activeIndex ? { ...step, state: 'error' } : step),
      }))
    }
  }

  const checkOriginal = async () => {
    if (!snapshot || !trusted) return
    setLoading(true); setAuditCheck(null)
    try { setAuditCheck(await verifyAuditSnapshot(snapshot, trusted, token)) }
    catch (error) { setAuditCheck({ verified: false, error: error.message }) }
    finally { setLoading(false) }
  }

  const testTamper = async () => {
    if (!snapshot || !trusted || snapshot.records?.length < 3) return
    const candidate = structuredClone(snapshot)
    candidate.records[2] += ' DEMO-EDIT'
    setLoading(true); setTamperCheck(null)
    try { setTamperCheck(await verifyAuditSnapshot(candidate, trusted, token)) }
    catch (error) { setTamperCheck({ verified: false, error: error.message }) }
    finally { setLoading(false) }
  }

  const downloadSnapshot = () => {
    if (!snapshot) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(snapshot, null, 2)], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'joinsense-audit-snapshot.json'
    link.click()
    URL.revokeObjectURL(url)
  }

  const checkpoint = checkpointOf(snapshot)
  const profiles = monitor?.profiles || []
  const alertProfiles = profiles.filter(profile => profile.alert)
  const demoProfile = profiles.find(profile => profile.family === CUSUM_FAMILY)
  const demoHasPriorEvidence = hasPriorCusumEvidence(demoProfile)

  return (
    <div className="page-stack">
      <section className="page-intro">
        <div><p className="eyebrow">RUNTIME PROTECTION · INTEGRITY · AUDIT</p><h2>Security & audit console</h2><p>Review live controls, run safe demonstrations, and inspect the signed audit history.</p></div>
        <button className="secondary-btn" onClick={loadPublicStatus}>Refresh service status</button>
      </section>

      <div className="security-status-grid">
        <article className="security-status-card"><span className="eyebrow">QUERY GATE</span><strong>AST + reviewed policy</strong><p>Only approved SELECT patterns proceed to planning and execution.</p></article>
        <article className="security-status-card"><span className="eyebrow">ANOMALY FILTER</span><strong className={forest?.is_fitted ? 'text-good' : 'text-warning'}>{forest ? (forest.is_fitted ? 'Forest fitted' : 'Forest not fitted') : 'Checking…'}</strong><p>{forest ? `${forest.n_samples_trained} model samples · features: ${(forest.feature_vector || []).join(', ')}` : 'Isolation Forest status is loading.'}</p></article>
        <article className="security-status-card"><span className="eyebrow">SIGNED MODEL RELEASES</span><strong>{engine ? `${statusLabel(engine.releases?.optimizer?.verified)} · ${statusLabel(engine.releases?.forest?.verified)}` : 'Checking…'}</strong><p>Optimizer and anomaly model artifacts are checked by the AI service.</p></article>
      </div>

      <section className="section">
        <div className="section-heading"><div><p className="eyebrow">ADMINISTRATOR ACCESS</p><h2>Monitor and audit access</h2></div><span className="data-badge">Token stays in this page’s memory</span></div>
        <form className="token-form" onSubmit={loadProtectedStatus}>
          <label>Administrator token<input type="password" autoComplete="off" value={token} onChange={event => setToken(event.target.value)} placeholder="Paste the local demo admin token" required /></label>
          <button className="primary-btn" disabled={loading}>{loading ? 'Loading…' : 'Load protected status'}</button>
        </form>
        {pageError && <div className="notice-card notice-error" role="alert">{pageError}</div>}
      </section>

      <section className="section">
        <div className="section-heading"><div><p className="eyebrow">SQL VALIDATION</p><h2>Reviewed-query policy check</h2></div><span className="data-badge">Read-only probe</span></div>
        <p className="muted-copy">This probe changes only the requested LIMIT on a known SELECT template. The middleware should reject this unreviewed variation before database execution.</p>
        <div className="probe-row"><code>{FIREWALL_PROBE}</code><button className="secondary-btn" onClick={runFirewallProbe}>Run policy check</button></div>
        {firewallResult && <div className={`notice-card ${firewallResult.blocked ? 'notice-good' : firewallResult.error ? 'notice-error' : 'notice-warning'}`}>
          {firewallResult.state === 'running' ? 'Submitting policy check…' : firewallResult.blocked ? `Rejected before execution · HTTP ${firewallResult.status}` : firewallResult.error ? `Request error · ${firewallResult.error}` : `Policy check returned HTTP ${firewallResult.status}; inspect the server response`}
          {firewallResult.detail && <pre className="compact-pre">{firewallResult.detail}</pre>}
        </div>}
      </section>

      <section className="section">
        <div className="section-heading"><div><p className="eyebrow">CUSUM BEHAVIOR MONITOR</p><h2>Query-range alerts and approvals</h2></div>{monitor && <span className="data-badge">{monitor.mode} · warm-up {monitor.warmup} · threshold {monitor.threshold}</span>}</div>
        <p className="muted-copy">Run the reviewed cast ID-range query sequence. The first two requests repeat one baseline interval; the next two use separated ranges outside it. The live score and decision update while each read-only query executes. Observe mode records alerts and allows requests to continue. Timing separates the full UI request from middleware and PostgreSQL measurements.</p>
        <div className="action-row"><button className="primary-btn" disabled={!token || loading || ['checking', 'running', 'done', 'blocked'].includes(scenario?.state) || demoHasPriorEvidence} onClick={runCusumSequence}>{scenario?.state === 'checking' ? 'Checking CUSUM profile…' : scenario?.state === 'running' ? `Running query ${(scenario.activeIndex ?? 0) + 1}/4…` : scenario?.state === 'done' ? 'CUSUM sequence complete' : scenario?.state === 'blocked' || demoHasPriorEvidence ? 'Alert recorded — start a fresh demo' : 'Run CUSUM demo sequence'}</button>{token && <button className="secondary-btn" disabled={loading} onClick={loadProtectedStatus}>Refresh monitor and audit</button>}</div>
        {scenario?.state === 'done' && <div className="notice-card notice-good">Completed all four read-only range checks. Review each query’s live monitor score and decision below; the monitor and signed audit snapshot are refreshed.</div>}
        {(scenario?.state === 'blocked' || (demoHasPriorEvidence && scenario?.state !== 'running' && scenario?.state !== 'done')) && <div className="notice-card notice-warning">{scenario?.message || 'This query profile already recorded out-of-baseline evidence. Start a fresh guide-demo session to replay the score progression.'}</div>}
        {scenario?.state === 'error' && <div className="notice-card notice-error">CUSUM sequence stopped: {scenario.error}</div>}
        {monitor && <div className="monitor-summary"><span>Mode <b>{monitor.mode}</b></span><span>Warm-up <b>{monitor.warmup} requests</b></span><span>Threshold <b>{monitor.threshold}</b></span><span>Profiles <b>{profiles.length}</b></span></div>}
        {profiles.length === 0 && monitor && <div className="empty-state">No query-family profiles yet. Run the sequence above to populate the monitor.</div>}
        {scenario?.steps?.length > 0 && <div className="cusum-run" aria-live="polite">
          <div className="cusum-run-heading"><b>Live query-by-query results</b><span>{scenario.completed}/4 complete</span></div>
          <div className="cusum-progress"><span style={{ width: `${(scenario.completed / CUSUM_SEQUENCE.length) * 100}%` }} /></div>
          <div className="cusum-step-list">{scenario.steps.map((step, index) => {
            const decision = cusumDecision(step.profile, step.warmup ?? monitor?.warmup ?? 2)
            const alerted = Boolean(step.profile?.alert)
            return <article className={`cusum-step ${alerted ? 'cusum-step-alert' : ''} ${step.state === 'running' ? 'cusum-step-running' : ''}`} key={step.label}>
              <div className="cusum-step-title"><div><span className="cusum-step-number">{index + 1}</span><b>{step.label}</b><span className={`cusum-state cusum-state-${step.state}`}>{step.state === 'done' ? 'Query complete' : step.state === 'running' ? 'Query running' : step.state === 'error' ? 'Query failed' : 'Waiting'}</span></div>
                {step.profile && <strong className={alerted ? 'cusum-score score-alert' : 'cusum-score'}>CUSUM {Number(step.profile.score || 0).toFixed(2)} / {Number(step.threshold ?? monitor?.threshold ?? 1).toFixed(2)}</strong>}
              </div>
              <p className="cusum-range">Cast ID interval <code>{step.bounds}</code> · {decision}</p>
              {step.profile && <div className="cusum-step-metrics"><span>Baseline <b>{step.profile.low}–{step.profile.high}</b></span><span>Samples <b>{step.profile.samples}</b></span><span>Alert <b>{alerted ? 'Yes' : 'No'}</b></span>{step.requestMs != null && <span>Full UI request <b>{formatMilliseconds(step.requestMs)}</b></span>}{step.middlewareMs != null && <span>Middleware total <b>{formatMilliseconds(step.middlewareMs)}</b></span>}{step.latencyMs != null && <span>DB wait + JDBC <b>{formatMilliseconds(step.latencyMs)}</b></span>}</div>}
              {step.state === 'running' && !step.profile && <p className="cusum-wait">Waiting for the middleware’s CUSUM decision…</p>}
              <details className="cusum-sql"><summary>Show SQL for this step</summary><code>{step.sql}</code></details>
            </article>
          })}</div>
        </div>}
        {profiles.length > 0 && (alertProfiles.length > 0
          ? <div className="profile-list">{alertProfiles.map(profile => <ApprovalForm key={`${profile.id}-${profile.alertLow}-${profile.alertHigh}`} profile={profile} submit={approve} busy={loading} />)}</div>
          : <div className="empty-state">No CUSUM alert is active. A range approval will appear here only after a query crosses the threshold.</div>)}
      </section>

      <section className="section">
        <div className="section-heading"><div><p className="eyebrow">ED25519 + SHA-256 MERKLE TREE</p><h2>Tamper-evident audit history</h2></div>{snapshot && <span className="data-badge">{checkpoint.size ?? snapshot.records?.length ?? 0} records</span>}</div>
        <p className="muted-copy">The signed checkpoint authenticates the ordered event history. The tamper demo edits a local copy only; it never changes the committed server log.</p>
        <div className="audit-controls">
          <button className="secondary-btn" disabled={!token || loading} onClick={refreshAudit}>Load signed snapshot</button>
          <button className="secondary-btn" disabled={!snapshot || loading} onClick={() => setTrusted(snapshot)}>Pin current snapshot as trusted baseline</button>
          <button className="secondary-btn" disabled={!snapshot} onClick={downloadSnapshot}>Download snapshot</button>
        </div>
        {snapshot && <>
          <div className="audit-root"><span>Merkle root</span><code>{checkpoint.root || 'Unavailable'}</code><span>Trusted baseline: {trusted?.records?.length ?? 0} records</span></div>
          <div className="audit-controls">
            <button className="primary-btn" disabled={loading || !trusted} onClick={checkOriginal}>Verify current snapshot</button>
            <button className="danger-btn" disabled={loading || !trusted || snapshot.records?.length < 3} onClick={testTamper}>Test tamper on copy</button>
          </div>
          {snapshot.records?.length < 3 && <p className="source-note">Run queries first to create at least three records for the tamper demonstration.</p>}
          {auditCheck && <div className={`notice-card ${auditCheck.verified ? 'notice-good' : 'notice-error'}`}>{auditCheck.verified ? `PASS · Signed snapshot verified (${auditCheck.record_count} records).` : `Verification failed · ${auditCheck.error}`}</div>}
          {tamperCheck && <div className={`notice-card ${!tamperCheck.verified && tamperCheck.changed_positions?.length ? 'notice-good' : 'notice-warning'}`}>{!tamperCheck.verified && tamperCheck.changed_positions?.length ? `PASS · Tampered copy rejected; changed record position(s): ${tamperCheck.changed_positions.join(', ')}. The server history was not modified.` : `Tamper check result · ${tamperCheck.error || 'The modified copy was accepted; review the audit verifier.'}`}</div>}
          <div className="audit-record-list">
            {(snapshot.records || []).slice(-6).reverse().map((raw, index) => {
              const item = readRecord(raw)
              return <div className="audit-record" key={`${item.sequence}-${index}`}><b>#{item.sequence ?? '?'}</b><span>{item.type ?? 'event'}</span><time>{item.timestamp ? new Date(item.timestamp).toLocaleTimeString() : ''}</time></div>
            })}
            {snapshot.records?.length === 0 && <div className="empty-state">The signed empty checkpoint is ready. Run a query to add audit events.</div>}
          </div>
        </>}
      </section>

      <p className="security-footnote">Feedback receipts authenticate the middleware’s execution result and prevent replayed or altered feedback from updating the learner. Online PPO updates may be disabled in the guide-demo configuration.</p>
    </div>
  )
}
