import { compareRuns } from './queryComparison'

const time = ms => Number.isFinite(ms) ? `${ms.toFixed(2)} ms` : '—'

function OutputRows({ run }) {
  if (run.query_status !== 'ok' || !run.result_set) {
    return <div className="notice-card notice-error" role="alert">
      {run.query_status === 'timeout' ? 'PostgreSQL cancelled the query or it timed out.' :
        'The query failed. Check the SQL and column names.'} No rows returned.
    </div>
  }
  const { columns, rows, truncated } = run.result_set
  return <div className="query-rows">
    <div className="section-heading">
      <h3>{truncated ? 'Result preview' : 'Query results'}</h3>
      <span className="status-pill">{rows.length} {rows.length === 1 ? 'row' : 'rows'} {truncated ? 'shown' : 'returned'}</span>
    </div>
    {truncated && <div className="notice-card notice-warning">Output reached a row, column or text limit. Timings cover this preview only.</div>}
    <div className="table-scroll">
      <table className="data-table" aria-label={run.request_mode === 'postgres' ? 'PostgreSQL rows' : 'Optimizer rows'}>
        <thead><tr>{columns.map((column, i) => <th scope="col" key={i}>{column.label}<small>{column.type}</small></th>)}</tr></thead>
        <tbody>
          {rows.map((row, index) => <tr key={index}>{row.map((cell, i) => <td key={i}>
            {cell === null ? <em>NULL</em> : cell === '' ? <em>Empty string</em> : cell}
          </td>)}</tr>)}
          {!rows.length && <tr><td colSpan={columns.length}>No rows matched this query.</td></tr>}
        </tbody>
      </table>
    </div>
  </div>
}

const messages = {
  partial: 'Preview only. Select fewer columns or add an ordered LIMIT to compare complete results.',
  failed: 'At least one run failed or has missing data. No timing verdict.',
  different: 'Columns, values or row order differ. Check both outputs and use a deterministic ORDER BY.',
  fallback: 'Results match. Both runs used the PostgreSQL default plan.',
}

function Verdict({ postgres, optimized }) {
  const { state, savedMs } = compareRuns(postgres, optimized)
  if (state !== 'match') return <div className={`notice-card ${state === 'fallback' ? 'notice-neutral' : 'notice-warning'}`}>{messages[state]}</div>
  const tie = Math.abs(savedMs) < 0.005
  return <div className={`notice-card ${savedMs > 0 && !tie ? 'notice-good' : 'notice-neutral'}`}>
    <b>Results match.</b> {tie ? 'Browser times tied.' :
      `The optimizer took ${time(Math.abs(savedMs))} ${savedMs > 0 ? 'less' : 'more'} end to end on this run.`}
  </div>
}

const selectionMs = run => {
  if (run.request_mode === 'postgres') return null
  const parts = ['extract_ms', 'filter_estimate_ms', 'optimize_http_ms', 'guard_ms']
    .map(key => run.latency_breakdown_ms?.[key])
  return parts.every(Number.isFinite) ? parts.reduce((total, ms) => total + ms, 0) : null
}

const stages = [
  ['Browser round trip', run => run.browser_ms],
  ['Middleware total', run => run.handler_ms],
  ['Plan selection', selectionMs],
  ['Feedback', run => run.latency_breakdown_ms?.feedback_http_ms],
  ['Connection wait', run => run.latency_breakdown_ms?.pool_wait_ms],
  ['First batch', run => run.execute_ms],
  ['Fetch & decode', run => run.fetch_ms],
  ['JDBC total', run => run.jdbc_ms],
]

export default function QueryOutput({ result, baseline, first }) {
  return <div className="query-output">
    {baseline && <Verdict postgres={baseline} optimized={result} />}
    {baseline && baseline.query_status !== 'ok' && <div className="notice-card notice-warning" role="alert">
      PostgreSQL baseline {baseline.query_status === 'timeout' ? 'timed out or was cancelled' : 'failed'}. {result.query_status === 'ok' && 'The displayed rows belong to the optimizer request.'}
    </div>}
    <OutputRows run={result} />
    {baseline && <details className="sql-details"><summary>View PostgreSQL results and SQL</summary>
      <OutputRows run={baseline} /><pre className="compact-pre">{baseline.executed_sql}</pre>
    </details>}
    <div className="section-heading"><h3>{baseline ? 'Live comparison' : 'Live timings'}</h3>
      <span className="status-pill">{result.active_connections} active connection{result.active_connections === 1 ? '' : 's'}</span>
    </div>
    <div className="table-scroll">
      <table className="data-table run-timings">
        <thead><tr><th scope="col">Measurement</th>{baseline && <th scope="col">PostgreSQL</th>}<th scope="col">Optimizer</th></tr></thead>
        <tbody>{stages.map(([label, get]) => <tr key={label}>
          <th scope="row">{label}</th>{baseline && <td>{time(get(baseline))}</td>}<td>{time(get(result))}</td>
        </tr>)}</tbody>
      </table>
    </div>
    {baseline && <p className="source-note">{first === 'postgres' ? 'PostgreSQL' : 'Optimizer'} ran first. Separate requests can see different data and cache conditions. Repeat to reverse the order.</p>}
    <p className="source-note">Plan selection includes feature extraction, row estimates, AI and guard checks. JDBC covers the first batch and remaining reads. The browser round trip includes the middleware and JSON decoding.</p>
  </div>
}
