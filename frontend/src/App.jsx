import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api } from './api.js'
import Icon from './icons.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Agents from './pages/Agents.jsx'
import Benchmarks from './pages/Benchmarks.jsx'
import BenchmarkDetail from './pages/BenchmarkDetail.jsx'
import Runs from './pages/Runs.jsx'
import RunDetail from './pages/RunDetail.jsx'
import Reports from './pages/Reports.jsx'

const UserContext = createContext(null)
export const useUser = () => useContext(UserContext)

const NAV = [
  ['/', 'Overview', 'overview', 'Summary and how it works'],
  ['/benchmarks', 'Benchmarks', 'benchmarks', 'Tests you can run'],
  ['/runs', 'Results', 'runs', 'Compare agents, find the winner'],
  ['/agents', 'Agents', 'agents', 'The AI tools being tested'],
  ['/reports', 'SQL Reports', 'reports', 'Database queries behind it'],
]

const initials = (name = '') => name.split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase()

export default function App() {
  const [users, setUsers] = useState([])
  const [userId, setUserId] = useState(() => Number(localStorage.getItem('mp_user')) || 1)
  const [health, setHealth] = useState(null)
  const [theme, setTheme] = useState(() => localStorage.getItem('mp_theme_v2') || 'light')

  useEffect(() => {
    api.get('/users').then(setUsers).catch(() => {})
    api.get('/health').then(setHealth).catch((e) => setHealth({ error: e.message }))
  }, [])
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('mp_theme_v2', theme)
  }, [theme])

  const user = users.find((u) => u.user_id === userId)
  const choose = (id) => { setUserId(id); localStorage.setItem('mp_user', id) }

  return (
    <UserContext.Provider value={{ user, userId, canWrite: user && user.role !== 'viewer' }}>
      <div className="shell">
        <aside className="sidebar">
          <Link to="/" className="brand">
            <span className="logo"><Icon name="layers" size={18} /></span>
            <div><strong>ModelPilot</strong><small>Find the best AI agent</small></div>
          </Link>
          <nav>
            {NAV.map(([to, label, icon, sub]) => (
              <NavLink key={to} to={to} end={to === '/'}>
                <Icon name={icon} /><span className="nav-text">{label}<small>{sub}</small></span>
              </NavLink>
            ))}
          </nav>

          <div className="side-bottom">
            <button className="theme-toggle" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
              <Icon name={theme === 'dark' ? 'moon' : 'sun'} />
              <span>Dark mode</span>
              <span className={`switch ${theme === 'dark' ? 'on' : ''}`}><i /></span>
            </button>
            <div className="db-card">
              {health?.error ? (
                <span className="dot bad" title={health.error}>Database offline</span>
              ) : health ? (
                <span className="dot ok">PostgreSQL · {health.tables} tables</span>
              ) : <span className="dot">Connecting…</span>}
              <small>CSC204 Database Systems</small>
            </div>
            <div className="user-card">
              <span className="avatar">{initials(user?.full_name)}</span>
              <div className="user-meta">
                <small>Acting as</small>
                <select value={userId} onChange={(e) => choose(Number(e.target.value))} aria-label="Acting as">
                  {users.map((u) => <option key={u.user_id} value={u.user_id}>{u.full_name}</option>)}
                </select>
                <small className="role">{user?.role}{user?.role === 'viewer' ? ' · read-only' : ''}</small>
              </div>
            </div>
          </div>
        </aside>

        <main>
          <header className="topbar">
            <GlobalSearch />
            <Alerts />
          </header>
          <div className="content">
            {health?.error && (
              <div className="alert">
                Cannot reach the database: {health.error}. Start PostgreSQL and the API (see README).
              </div>
            )}
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/agents" element={<Agents />} />
              <Route path="/benchmarks" element={<Benchmarks />} />
              <Route path="/benchmarks/:id" element={<BenchmarkDetail />} />
              <Route path="/runs" element={<Runs />} />
              <Route path="/runs/:id" element={<RunDetail />} />
              <Route path="/reports" element={<Reports />} />
            </Routes>
          </div>
        </main>
      </div>
    </UserContext.Provider>
  )
}

/** Close a popover when clicking outside it or changing page. */
function usePopover() {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname])
  useEffect(() => {
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  return { open, setOpen, ref }
}

const KIND_ICON = { agent: 'agents', benchmark: 'benchmarks', run: 'runs', task: 'layers' }

function GlobalSearch() {
  const [q, setQ] = useState('')
  const [hits, setHits] = useState([])
  const [active, setActive] = useState(0)
  const { open, setOpen, ref } = usePopover()
  const nav = useNavigate()

  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return }
    const t = setTimeout(() => api.get(`/search?q=${encodeURIComponent(q)}`).then((h) => { setHits(h); setActive(0) })
      .catch(() => setHits([])), 150)
    return () => clearTimeout(t)
  }, [q])

  const go = (h) => { nav(h.link); setQ(''); setOpen(false) }
  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
    if (e.key === 'Enter' && hits[active]) go(hits[active])
    if (e.key === 'Escape') setOpen(false)
  }

  return (
    <div className="search" ref={ref}>
      <Icon name="search" size={16} />
      <input value={q} placeholder="Search for an agent, test or result…" onFocus={() => setOpen(true)}
        onChange={(e) => { setQ(e.target.value); setOpen(true) }} onKeyDown={onKey} aria-label="Search" />
      {open && q.trim().length >= 2 && (
        <div className="popover search-results">
          {hits.length === 0 && <div className="empty small">No matches for “{q}”</div>}
          {hits.map((h, i) => (
            <button key={`${h.kind}${h.label}${i}`} className={`pop-item ${i === active ? 'active' : ''}`}
              onMouseEnter={() => setActive(i)} onClick={() => go(h)}>
              <span className="pop-icon"><Icon name={KIND_ICON[h.kind] || 'layers'} size={15} /></span>
              <span><b>{h.label}</b><small>{h.kind} · {h.sub}</small></span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function Alerts() {
  const [items, setItems] = useState([])
  const { open, setOpen, ref } = usePopover()
  const loc = useLocation()
  useEffect(() => { api.get('/stats').then((s) => setItems(s.alerts)).catch(() => {}) }, [loc.pathname])

  return (
    <div className="alerts" ref={ref}>
      <button className="icon-btn" onClick={() => setOpen(!open)} aria-label={`Alerts (${items.length})`}>
        <Icon name="bell" />
        {items.length > 0 && <span className="pip">{items.length}</span>}
      </button>
      {open && (
        <div className="popover alert-list">
          <div className="pop-head">Needs attention</div>
          {items.length === 0 && <div className="empty small">Everything looks good.</div>}
          {items.map((a, i) => (
            <Link key={i} to={a.link} className="pop-item">
              <span className={`pop-icon ${a.kind === 'failed_run' ? 'bad' : 'warn'}`}><Icon name="alert" size={15} /></span>
              <span><b>{a.text}</b><small>{a.detail}</small></span>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
