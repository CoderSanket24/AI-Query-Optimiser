// A single pair of requests is an observation, never a benchmark estimate.
export function compareRuns(postgres, optimized) {
  if ([postgres, optimized].some(run => run?.query_status !== 'ok' ||
    !run.result_set || !Number.isFinite(run.browser_ms))) return { state: 'failed' }

  const a = postgres.result_set
  const b = optimized.result_set
  if (a.truncated || b.truncated) return { state: 'partial' }
  if (JSON.stringify(a.columns) !== JSON.stringify(b.columns) ||
      JSON.stringify(a.rows) !== JSON.stringify(b.rows)) return { state: 'different' }
  if (!optimized.hint_applied) return { state: 'fallback' }
  return { state: 'match', savedMs: postgres.browser_ms - optimized.browser_ms }
}
