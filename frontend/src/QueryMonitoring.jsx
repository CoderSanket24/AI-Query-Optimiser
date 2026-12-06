import { useState } from 'react'

function ApprovalForm({ profile, submit, busy }) {
  const [low, setLow] = useState(profile.observedLow < 2147483648 ? profile.observedLow : profile.low)
  const [high, setHigh] = useState(profile.observedHigh >= 0 ? profile.observedHigh : profile.high)
  const [recurring, setRecurring] = useState(false)
  const [day, setDay] = useState(1)
  const [hour, setHour] = useState(0)
  const [duration, setDuration] = useState(1)
  const [expiry, setExpiry] = useState(1)
  return <form className="section" onSubmit={event => {
    event.preventDefault()
    submit(profile.id, {
      low: Number(low), high: Number(high), expiresAt: Date.now() + Number(expiry) * 3600000,
      dayOfMonth: recurring ? Number(day) : 0, hourUtc: recurring ? Number(hour) : 0,
      durationHours: recurring ? Number(duration) : 24,
    })
  }}>
    <h3>{profile.alert ? 'Scan alert' : 'Query profile'}</h3>
    <p><code>{profile.family}</code></p>
    <p>Baseline {profile.low}–{profile.high} · {profile.samples} observations · CUSUM {profile.score.toFixed(2)}</p>
    <div className="status-grid">
      <label>Approve from <input required type="number" min="0" max="2147483647" value={low} onChange={e => setLow(e.target.value)} /></label>
      <label>Approve through <input required type="number" min={low} max="2147483647" value={high} onChange={e => setHigh(e.target.value)} /></label>
      <label>Approval expires in hours <input required type="number" min="1" max="8784" value={expiry} onChange={e => setExpiry(e.target.value)} /></label>
      <label><input type="checkbox" checked={recurring} onChange={e => setRecurring(e.target.checked)} /> Monthly scheduled report</label>
      {recurring && <>
        <label>Day of month <input required type="number" min="1" max="31" value={day} onChange={e => setDay(e.target.value)} /></label>
        <label>Start hour UTC <input required type="number" min="0" max="23" value={hour} onChange={e => setHour(e.target.value)} /></label>
        <label>Duration in hours <input required type="number" min="1" max={24 - Number(hour)} value={duration} onChange={e => setDuration(e.target.value)} /></label>
      </>}
    </div>
    <button className="run-btn" disabled={busy} type="submit">{recurring ? 'Approve monthly schedule' : 'Approve this reporting window'}</button>
    {profile.approvals.map((a, i) => <p key={i}>Approved {a.low}–{a.high} until {new Date(a.expiresAt).toLocaleString()}
      {a.dayOfMonth > 0 && ` · Day ${a.dayOfMonth}, ${a.hourUtc}:00 UTC for ${a.durationHours} hours`}</p>)}
  </form>
}

export default function QueryMonitoring() {
  const [token, setToken] = useState('')
  const [status, setStatus] = useState(null)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  async function request(path = '', body) {
    const response = await fetch('/api/security/query-monitor' + path, {
      method: body ? 'POST' : 'GET',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      ...(body ? { body: JSON.stringify(body) } : {}),
    })
    if (!response.ok) throw new Error(`Request failed (${response.status}). Check administrator access and approval bounds.`)
    return response.json()
  }
  async function refresh(event) {
    event?.preventDefault()
    setBusy(true); setMessage('')
    try { setStatus(await request()) }
    catch (error) { setStatus(null); setMessage(error.message) }
    finally { setBusy(false) }
  }
  async function approve(id, body) {
    setBusy(true); setMessage('')
    try {
      await request(`/${id}/approvals`, body)
      setStatus(await request())
      setMessage('Approval saved. Matching queries can run at normal speed.')
    } catch (error) { setMessage(error.message) }
    finally { setBusy(false) }
  }
  return <div>
    <form className="section" onSubmit={refresh}>
      <h2>Query monitoring</h2>
      <label>Administrator token <input type="password" autoComplete="off" value={token} onChange={e => { setToken(e.target.value); setStatus(null) }} required /></label>
      <button className="run-btn" disabled={busy}>{busy ? 'Loading…' : 'Refresh monitoring'}</button>
    </form>
    {message && <p role="status">{message}</p>}
    {status && <>
      <p>Mode {status.mode} · Baseline requires {status.warmup} requests per query pattern.</p>
      {status.profiles.length === 0 && <p>No supported query ranges have been observed yet.</p>}
      {status.profiles.map(profile => <ApprovalForm key={profile.id} profile={profile} submit={approve} busy={busy} />)}
    </>}
  </div>
}
