// Thin wrapper around the FastAPI backend (proxied at /api by Vite).
async function request(method, path, body) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (res.status === 204) return null
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const d = data.detail
    const msg = Array.isArray(d) ? d.map((e) => `${e.loc?.slice(-1)[0]}: ${e.msg}`).join('; ') : d
    throw new Error(msg || `HTTP ${res.status}`)
  }
  return data
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b) => request('POST', p, b ?? {}),
  put: (p, b) => request('PUT', p, b),
  patch: (p, b) => request('PATCH', p, b),
  del: (p) => request('DELETE', p),
}

// ---- formatting helpers ----
export const fmt = {
  num: (v, d = 2) => (v == null ? '—' : Number(v).toFixed(d)),
  usd: (v) => (v == null ? '—' : `$${Number(v) < 0.01 ? Number(v).toFixed(5) : Number(v).toFixed(3)}`),
  ms: (v) => (v == null ? '—' : Number(v) >= 1000 ? `${(Number(v) / 1000).toFixed(2)}s` : `${Math.round(v)}ms`),
  pct: (v) => (v == null ? '—' : `${(Number(v) * 100).toFixed(0)}%`),
  date: (v) => (v ? new Date(v).toLocaleString() : '—'),
}
