import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

// Consistent colour per agent version across every chart.
const PALETTE = ['#4f46e5', '#0891b2', '#d97706', '#db2777', '#059669', '#7c3aed', '#dc2626']
export const colorFor = (versionId) => PALETTE[(Number(versionId) - 1) % PALETTE.length]

export function useLoad(path, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const reload = useCallback(() => {
    if (!path) return
    setError(null)
    api.get(path).then(setData).catch((e) => setError(e.message))
  }, [path])
  useEffect(reload, [reload, ...deps])
  return { data, error, reload, setData }
}

export function Loading({ error }) {
  if (error) return <div className="alert">{error}</div>
  return <div className="loading">Loading…</div>
}

export function Card({ title, actions, children, className = '' }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="card-head">
          {title && <h3>{title}</h3>}
          {actions && <div className="card-actions">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}

export function Stat({ label, value, hint }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      {hint && <span className="stat-hint">{hint}</span>}
    </div>
  )
}

const BADGE = {
  success: 'green', completed: 'green', active: 'green',
  failed: 'red', error: 'red', timeout: 'amber', running: 'blue', pending: 'grey',
  draft: 'grey', archived: 'grey', admin: 'blue', evaluator: 'green', viewer: 'grey',
  easy: 'green', medium: 'amber', hard: 'red', simulated: 'grey', llm: 'blue', http: 'amber', recorded: 'grey',
}
export function Badge({ children }) {
  return <span className={`badge ${BADGE[children] || 'grey'}`}>{children}</span>
}

export function Swatch({ id }) {
  return <span className="swatch" style={{ background: colorFor(id) }} />
}

/** Generic table for SQL result sets. */
export function DataTable({ columns, rows, render = {}, empty = 'No rows' }) {
  if (!rows?.length) return <div className="empty">{empty}</div>
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map((c) => <th key={c.key ?? c}>{c.label ?? c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {columns.map((c) => {
                const key = c.key ?? c
                return <td key={key}>{render[key] ? render[key](r[key], r) : fmtCell(r[key])}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function fmtCell(v) {
  if (v == null) return <span className="muted">null</span>
  if (typeof v === 'boolean') return v ? 'true' : 'false'
  if (typeof v === 'object') return <code>{JSON.stringify(v)}</code>
  if (typeof v === 'string' && /^\d{4}-\d\d-\d\dT/.test(v)) return new Date(v).toLocaleString()
  return String(v)
}

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const run = async (fn, okText) => {
    setBusy(true); setMsg(null)
    try {
      const r = await fn()
      if (okText) setMsg({ ok: true, text: okText })
      return r
    } catch (e) {
      setMsg({ ok: false, text: e.message })
    } finally {
      setBusy(false)
    }
  }
  const Message = () => (msg ? <div className={msg.ok ? 'notice' : 'alert'}>{msg.text}</div> : null)
  return { busy, run, Message }
}
