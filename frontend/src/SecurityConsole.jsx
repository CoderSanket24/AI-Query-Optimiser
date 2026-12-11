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
const CUSUM_YEARS = [2025, 2025, 1980, 1981]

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

function ApprovalForm({ profile, submit, busy }) {
  const [low, setLow] = useState(profile.observedLow < 2147483648 ? profile.observedLow : profile.low)
  const [high, setHigh] = useState(profile.observedHigh >= 0 ? profile.observedHigh : profile.high)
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
      <p className="muted-copy">Baseline {profile.low}–{profile.high} · {profile.samples} observations</p>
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
    setScenario({ state: 'running', completed: 0, years: [] })
    try {
      const completed = []
      for (const year of CUSUM_YEARS) {
        const response = await executeQuery(`SELECT t.title FROM title t JOIN cast_info ci ON t.id=ci.movie_id WHERE t.production_year=${year} LIMIT 10`)
        completed.push({ year, response })
        setScenario({ state: 'running', completed: completed.length, years: [...completed] })
      }
      const status = await fetchQueryMonitor(token)
      setMonitor(status)
      const currentSnapshot = await fetchAuditSnapshot(token)
      setSnapshot(currentSnapshot)
      setTrusted(current => !current || ((current.records?.length || 0) < 3 && (currentSnapshot.records?.length || 0) >= 3) ? currentSnapshot : current)
      setScenario({ state: 'done', completed: completed.length, years: completed })
    } catch (error) {
      setScenario(current => ({ ...current, state: 'error', error: error.message }))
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
        <div className="section-heading"><div><p className="eyebrow">SQL VALIDATION</p><h2>Firewall demonstration</h2></div><span className="data-badge">Read-only probe</span></div>
        <p className="muted-copy">This probe changes only the requested LIMIT on a known SELECT template. It should be rejected by the reviewed-query policy before database execution.</p>
        <div className="probe-row"><code>{FIREWALL_PROBE}</code><button className="secondary-btn" onClick={runFirewallProbe}>Run policy probe</button></div>
        {firewallResult && <div className={`notice-card ${firewallResult.blocked ? 'notice-good' : firewallResult.error ? 'notice-error' : 'notice-warning'}`}>
          {firewallResult.state === 'running' ? 'Submitting safe policy probe…' : firewallResult.blocked ? `Blocked before execution · HTTP ${firewallResult.status}` : firewallResult.error ? `Request error · ${firewallResult.error}` : `Probe returned HTTP ${firewallResult.status}; inspect the server response`}
          {firewallResult.detail && <pre className="compact-pre">{firewallResult.detail}</pre>}
        </div>}
      </section>

      <section className="section">
        <div className="section-heading"><div><p className="eyebrow">CUSUM BEHAVIOR MONITOR</p><h2>Query-range alerts and approvals</h2></div>{monitor && <span className="data-badge">{monitor.mode} · warm-up {monitor.warmup} · threshold {monitor.threshold}</span>}</div>
        <p className="muted-copy">Run the prepared range sequence on a clean demo session to produce the profile and alert. In observe mode, the alert is recorded while the query is allowed to continue.</p>
        <div className="action-row"><button className="primary-btn" disabled={!token || loading || scenario?.state === 'running'} onClick={runCusumSequence}>{scenario?.state === 'running' ? `Running ${scenario.completed}/4…` : 'Run CUSUM demo sequence'}</button>{token && <button className="secondary-btn" disabled={loading} onClick={loadProtectedStatus}>Refresh monitor and audit</button>}</div>
        {scenario?.state === 'done' && <div className="notice-card notice-good">Completed the four read-only requests: {scenario.years.map(item => item.year).join(' → ')}. The monitor and audit snapshot have been refreshed.</div>}
        {scenario?.state === 'error' && <div className="notice-card notice-error">CUSUM sequence stopped: {scenario.error}</div>}
        {monitor && <div className="monitor-summary"><span>Mode <b>{monitor.mode}</b></span><span>Warm-up <b>{monitor.warmup} requests</b></span><span>Threshold <b>{monitor.threshold}</b></span><span>Profiles <b>{profiles.length}</b></span></div>}
        {profiles.length === 0 && monitor && <div className="empty-state">No query-family profiles yet. Run the sequence above to populate the monitor.</div>}
        <div className="profile-list">{profiles.map(profile => <ApprovalForm key={profile.id} profile={profile} submit={approve} busy={loading} />)}</div>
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
