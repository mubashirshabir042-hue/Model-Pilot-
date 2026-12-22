import { useState } from 'react'
import { api } from '../api.js'
import { Card, DataTable, Loading, useLoad } from '../components.jsx'

export default function Reports() {
  const { data: list, error } = useLoad('/reports')
  const [active, setActive] = useState(null)
  const [result, setResult] = useState(null)
  const [err, setErr] = useState(null)
  if (!list) return <Loading error={error} />

  const open = (key) => {
    setActive(key); setResult(null); setErr(null)
    api.get(`/reports/${key}`).then(setResult).catch((e) => setErr(e.message))
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>SQL Reports</h1>
          <p className="muted">Ready-made database queries that answer questions like “which agent is best overall?”.
            Pick one on the left to see the SQL and its live result. <span className="db-note">Loaded from
            database/06_reports.sql and run read-only.</span></p>
        </div>
      </div>
      <div className="reports">
        <div className="report-list">
          {list.map((r) => (
            <button key={r.key} className={`report-item ${active === r.key ? 'active' : ''}`} onClick={() => open(r.key)}>
              <strong>{r.title}</strong>
              <small>{r.concepts}</small>
            </button>
          ))}
        </div>
        <div>
          {!active && <div className="empty">Choose a report on the left.</div>}
          {err && <div className="alert">{err}</div>}
          {active && !result && !err && <div className="loading">Running query…</div>}
          {result && (
            <>
              <Card title={result.title} actions={<span className="muted small">{result.rows.length} rows</span>}>
                <DataTable columns={result.columns} rows={result.rows} />
              </Card>
              <Card title="SQL">
                <pre className="sql">{result.sql};</pre>
              </Card>
            </>
          )}
        </div>
      </div>
    </>
  )
}
