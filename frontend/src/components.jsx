import { useCallback, useEffect, useId, useState } from 'react'
import { Area, AreaChart, Cell, Pie, PieChart, ResponsiveContainer } from 'recharts'
import { api } from './api.js'

// Consistent colour per agent version across every chart (fresh tones, readable on light and dark).
const PALETTE = ['#0d9488', '#0ea5e9', '#f59e0b', '#f43f5e', '#8b5cf6', '#22c55e', '#06b6d4', '#ec4899',
  '#84cc16', '#6366f1', '#fb923c', '#14b8a6', '#a855f7']
export const colorFor = (versionId) => PALETTE[(Number(versionId) - 1) % PALETTE.length]

// What happened to each answer: plain names and traffic-light colours
export const OUTCOMES = [
  ['success', 'Worked', '#10b981'],
  ['failed', 'Failed', '#f43f5e'],
  ['timeout', 'Too slow', '#f59e0b'],
  ['error', 'Crashed', '#94a3b8'],
]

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

/** A friendly one-line explanation box at the top of a page. */
export function Tip({ children }) {
  return <div className="tip"><span className="icon" aria-hidden>💡</span><div>{children}</div></div>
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

/* ---------- Dashboard widgets ---------- */

/** Tiny area chart for KPI tiles. */
export function Sparkline({ data, color = '#0d9488', height = 38 }) {
  const id = useId().replace(/:/g, '')
  if (!data || data.length < 2) return <div style={{ height }} />
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data.map((v, i) => ({ i, v }))} margin={{ top: 4, right: 0, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id={`sg${id}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.45} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        <Area type="monotone" dataKey="v" stroke={color} strokeWidth={2} fill={`url(#sg${id})`} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

/** Change vs previous value. betterWhen = 'up' | 'down'. */
export function Delta({ value, unit = '', betterWhen = 'up', digits = 1 }) {
  if (value == null || !Number.isFinite(value)) return <span className="delta flat">— no previous run</span>
  const good = betterWhen === 'up' ? value > 0 : value < 0
  const cls = Math.abs(value) < 1e-9 ? 'flat' : good ? 'up' : 'down'
  const arrow = value > 0 ? '↑' : value < 0 ? '↓' : '→'
  return <span className={`delta ${cls}`}>{arrow} {Math.abs(value).toFixed(digits)}{unit} <em>vs previous run</em></span>
}

export function KpiCard({ icon, label, value, delta, spark, color, hint }) {
  return (
    <div className="kpi" title={hint}>
      <div className="kpi-top">
        <span className="kpi-label">{label}</span>
        <span className="kpi-icon" style={{ color }}>{icon}</span>
      </div>
      <div className="kpi-value">{value}</div>
      {hint && <span className="kpi-hint">{hint}</span>}
      {delta}
      <Sparkline data={spark} color={color} />
    </div>
  )
}

/** Donut with a total in the middle and a legend beside it. */
export function Donut({ items, total, label = 'Total', size = 190 }) {
  const data = items.filter((i) => i.value > 0)
  return (
    <div className="donut">
      <div className="donut-chart" style={{ width: size, height: size }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data.length ? data : [{ name: 'none', value: 1, color: 'var(--line)' }]} dataKey="value"
              innerRadius="72%" outerRadius="100%" paddingAngle={data.length > 1 ? 2 : 0} stroke="none"
              startAngle={90} endAngle={-270} isAnimationActive={false}>
              {(data.length ? data : [{ color: 'rgba(127,127,127,.2)' }]).map((d, i) => <Cell key={i} fill={d.color} />)}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-center"><b>{total}</b><span>{label}</span></div>
      </div>
      <ul className="legend">
        {items.map((i) => (
          <li key={i.name}><i style={{ background: i.color }} />{i.name}
            <b>{i.value}</b><span className="muted">{total ? Math.round((i.value / total) * 100) : 0}%</span></li>
        ))}
      </ul>
    </div>
  )
}

/** Semi-circular gauge for a 0..1 value. */
export function Gauge({ value, label, size = 150 }) {
  const v = Math.max(0, Math.min(1, Number(value) || 0))
  const r = 52, c = Math.PI * r
  return (
    <div className="gauge" style={{ width: size }}>
      <svg viewBox="0 0 128 74" width={size}>
        <defs>
          <linearGradient id="gaugeGrad" x1="0" x2="1">
            <stop offset="0%" stopColor="#0d9488" /><stop offset="100%" stopColor="#0ea5e9" />
          </linearGradient>
        </defs>
        <path d="M12 66a52 52 0 0 1 104 0" fill="none" stroke="var(--track)" strokeWidth="10" strokeLinecap="round" />
        <path d="M12 66a52 52 0 0 1 104 0" fill="none" stroke="url(#gaugeGrad)" strokeWidth="10" strokeLinecap="round"
          strokeDasharray={`${c * v} ${c}`} />
      </svg>
      <div className="gauge-value"><b>{v.toFixed(3)}</b><span>{label}</span></div>
    </div>
  )
}

export function Progress({ value, max = 1, color }) {
  const pct = Math.max(0, Math.min(100, (Number(value) / max) * 100))
  return <div className="progress"><span style={{ width: `${pct}%`, background: color }} /></div>
}
