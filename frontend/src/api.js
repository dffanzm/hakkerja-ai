const API_BASE = import.meta.env.VITE_API_BASE_URL || ''

async function request(path, options = {}) {
  const headers = {
    ...(API_BASE.includes('ngrok') ? { 'ngrok-skip-browser-warning': 'true' } : {}),
    ...(options.headers || {}),
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers })
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json()
      if (body.detail) detail = body.detail
    } catch {
      // ignore json parse error
    }
    throw new Error(detail)
  }
  return res.json()
}

export const formatRupiah = (val) => {
  const num = Math.round(Number(val) || 0)
  const sign = num < 0 ? '-' : ''
  return `${sign}Rp${Math.abs(num).toLocaleString('id-ID')}`
}

export const api = {
  health: () => request('/api/health'),
  chat: (payload) =>
    request('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  extractSlip: (file, provider = 'auto') => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('provider', provider)
    return request('/api/slip/extract', { method: 'POST', body: fd })
  },
  monteCarlo: (payload, signal) =>
    request('/api/calculators/monte-carlo', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),
  bpjsTk: (payload, signal) =>
    request('/api/calculators/bpjs-tk', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),
  pesangon: (payload, signal) =>
    request('/api/calculators/pesangon', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),
  pkwt: (payload, signal) =>
    request('/api/calculators/pkwt', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),
  auditSampleCsv: () => request('/api/audit-csv/sample'),
  auditCsv: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return request('/api/audit-csv', { method: 'POST', body: fd })
  },
  corpusStats: () => request('/api/corpus/stats'),
  corpusSearch: (q, topK = 6) =>
    request(`/api/corpus/search?q=${encodeURIComponent(q)}&top_k=${topK}`),
}
