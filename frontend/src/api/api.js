// api.js
// ------
// All calls go to Spring Boot :8080 ONLY.
// FastAPI (:8000) is never called from the browser.
// Spring Boot AnalyticsController proxies the analytics endpoints.

const BASE = '/api';  // Vite proxy forwards to http://localhost:8080/api

export const executeQuery = async (sql, mode = 'optimized') => {
  const started = performance.now();
  const res = await fetch(`${BASE}/query/execute`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query: sql, mode }),
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(err);
  }
  const data = await res.json();
  return { ...data, browser_ms: performance.now() - started };
};

export const fetchSummary = async () => {
  const res = await fetch(`${BASE}/analytics/summary`);
  if (!res.ok) throw new Error('Failed to fetch summary');
  return res.json();
};

export const fetchHistory = async () => {
  const res = await fetch(`${BASE}/analytics/history`);
  if (!res.ok) throw new Error('Failed to fetch history');
  return res.json();
};

export const fetchImprovement = async (n = 50) => {
  const res = await fetch(`${BASE}/analytics/improvement?n=${n}`);
  if (!res.ok) throw new Error('Failed to fetch improvement data');
  return res.json();
};

export const fetchPpoStats = async () => {
  const res = await fetch(`${BASE}/analytics/ppo/stats`);
  if (!res.ok) throw new Error('Failed to fetch PPO stats');
  return res.json();
};

export const fetchAnomalyStatus = async () => {
  const res = await fetch(`${BASE}/analytics/anomaly`);
  if (!res.ok) throw new Error('Failed to fetch anomaly status');
  return res.json();
};

export const fetchCarbonSummary = async () => {
  const res = await fetch(`${BASE}/carbon/summary`);
  if (!res.ok) throw new Error('Failed to fetch carbon summary');
  return res.json();
};

export const fetchEngineHealth = async () => {
  const res = await fetch(`${BASE}/analytics/engine-health`);
  if (!res.ok) throw new Error('AI engine health is unavailable');
  return res.json();
};

export const fetchQueryMonitor = async (token) => {
  const res = await fetch(`${BASE}/security/query-monitor`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`Query monitor request failed (${res.status})`);
  return res.json();
};

export const fetchAuditSnapshot = async (token) => {
  const res = await fetch(`${BASE}/security/query-monitor/audit`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`Audit export failed (${res.status})`);
  return res.json();
};

export const verifyAuditSnapshot = async (candidate, trusted, token) => {
  const res = await fetch(`${BASE}/security/query-monitor/audit/verify`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ candidate, trusted }),
  });
  const body = await res.json();
  if (!res.ok && res.status !== 422) {
    throw new Error(body.error || `Audit verification request failed (${res.status})`);
  }
  return { ...body, httpStatus: res.status };
};
