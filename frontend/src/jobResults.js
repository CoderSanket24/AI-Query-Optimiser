export function describePair(pair) {
  const { postgres, optimized } = pair
  const plan = optimized.source === 'postgres' ? 'Default'
    : optimized.source === 'ppo' ? 'PPO'
    : optimized.source === 'search' ? (optimized.method === 'cardinality' ? 'Cardinality' : 'Search')
    : 'Unavailable'
  if (pair.result !== 'matched' || postgres.status !== 'ok' || optimized.status !== 'ok') {
    return { ...pair, plan, outcome: 'Unverified', saving: null }
  }
  if (!optimized.applied) return { ...pair, plan, outcome: 'Default', saving: null }
  const saving = 100 * (postgres.client_ms - optimized.client_ms) / postgres.client_ms
  const outcome = optimized.client_ms < postgres.client_ms * .95 ? 'Faster'
    : optimized.client_ms > postgres.client_ms * 1.05 ? 'Slower' : 'Similar'
  return { ...pair, plan, outcome, saving }
}

export function filterPairs(rows, search, plan, outcome) {
  const term = search.trim().toLowerCase()
  return rows.filter(row => row.id.includes(term) && (!plan || row.plan === plan)
    && (!outcome || row.outcome === outcome))
    .sort((a, b) => a.id.localeCompare(b.id, 'en', { numeric: true }))
}
