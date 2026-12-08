import { createContext, useContext, useEffect, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api.js'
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
  ['/', 'Overview'],
  ['/agents', 'Agents'],
  ['/benchmarks', 'Benchmarks'],
  ['/runs', 'Runs & Compare'],
  ['/reports', 'SQL Reports'],
]

export default function App() {
  const [users, setUsers] = useState([])
  const [userId, setUserId] = useState(() => Number(localStorage.getItem('mp_user')) || 1)
  const [health, setHealth] = useState(null)

  useEffect(() => {
    api.get('/users').then(setUsers).catch(() => {})
    api.get('/health').then(setHealth).catch((e) => setHealth({ error: e.message }))
  }, [])

  const user = users.find((u) => u.user_id === userId)
  const choose = (id) => { setUserId(id); localStorage.setItem('mp_user', id) }

  return (
    <UserContext.Provider value={{ user, userId, canWrite: user && user.role !== 'viewer' }}>
      <div className="shell">
        <aside className="sidebar">
          <div className="brand">
            <span className="logo">MP</span>
            <div>
              <strong>ModelPilot</strong>
              <small>Agent benchmarking</small>
            </div>
          </div>
          <nav>
            {NAV.map(([to, label]) => (
              <NavLink key={to} to={to} end={to === '/'}>{label}</NavLink>
            ))}
          </nav>
          <div className="db-status">
            {health?.error ? (
              <span className="dot bad" title={health.error}>Database offline</span>
            ) : health ? (
              <span className="dot ok">PostgreSQL · {health.tables} tables</span>
            ) : <span className="dot">Connecting…</span>}
          </div>
        </aside>

        <main>
          <header className="topbar">
            <div className="muted">CSC204 Database Systems · Semester project</div>
            <label className="acting">
              Acting as
              <select value={userId} onChange={(e) => choose(Number(e.target.value))}>
                {users.map((u) => (
                  <option key={u.user_id} value={u.user_id}>{u.full_name} ({u.role})</option>
                ))}
              </select>
            </label>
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
