import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, fmt } from '../api.js'
import { useUser } from '../App.jsx'
import { Badge, Card, DataTable, Loading, Swatch, useAction, useLoad } from '../components.jsx'

// Short label for a test case input, whatever the task's input shape is
const caseLabel = (v) => {
  const main = v.company ?? v.title ?? v.customer_name ?? v.input ?? Object.values(v).find((x) => typeof x === 'string')
  const extra = v.pain_point ?? v.issue_summary ?? ''
  return [main, extra].filter(Boolean).join(' — ').slice(0, 90) || 'view'
}

export default function BenchmarkDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { userId, canWrite } = useUser() || {}
  const { data: b, error, reload } = useLoad(`/benchmarks/${id}`)
  const { busy, run, Message } = useAction()
  const [crit, setCrit] = useState({ name: '', weight: 0.1, scoring_method: 'auto', description: '' })
  const [tc, setTc] = useState({ title: '', difficulty: 'medium', payload: null })
  const [notes, setNotes] = useState('')
  if (!b) return <Loading error={error} />
  const q = `?user_id=${userId}`
  const payloadText = tc.payload ?? JSON.stringify(b.input_template, null, 2)

  const act = (fn, ok) => run(fn, ok).then((r) => { reload(); return r })
  const startRun = async () => {
    const r = await run(() => api.post('/runs', { benchmark_id: b.benchmark_id, user_id: userId, notes: notes || null }))
    if (r) nav(`/runs/${r.run_id}`)
    else reload()
  }
  const addCase = (e) => {
    e.preventDefault()
    let payload
    try { payload = JSON.parse(payloadText) } catch { return run(() => Promise.reject(new Error('Input payload is not valid JSON'))) }
    act(() => api.post(`/benchmarks/${id}/test-cases${q}`, { title: tc.title, difficulty: tc.difficulty, input_payload: payload }), 'Test case added.')
  }
  const addCrit = (e) => {
    e.preventDefault()
    act(() => api.post(`/benchmarks/${id}/criteria${q}`, { ...crit, weight: Number(crit.weight) }), 'Criterion added.')
  }

  return (
    <>
      <div className="page-head">
        <div>
          <Link to="/benchmarks" className="muted small">← Benchmarks</Link>
          <h1>{b.name} <Badge>{b.status}</Badge></h1>
          <p className="muted">{b.goal}</p>
          <p className="muted small">Press <b>Run benchmark</b>: every agent below answers every example job, and each
            answer is scored with the rules below. The winner appears under Results.</p>
        </div>
        {canWrite && (
          <div className="head-actions">
            <select value={b.status} disabled={busy}
              onChange={(e) => act(() => api.patch(`/benchmarks/${id}/status${q}`, { status: e.target.value }), 'Status updated.')}>
              <option value="draft">draft</option><option value="active">active</option><option value="archived">archived</option>
            </select>
            <input placeholder="Run notes (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} />
            <button className="btn" disabled={busy} onClick={startRun}>{busy ? 'Running…' : 'Run benchmark'}</button>
          </div>
        )}
      </div>
      <Message />

      <div className="stats">
        <div className="stat"><span className="stat-label">Task type</span><span className="stat-value sm">{b.task_name}</span>
          {b.kit === 'generic' && <span className="muted small">generic scoring rules</span>}</div>
        <div className="stat"><span className="stat-label">Example jobs</span><span className="stat-value">{b.test_case_count}</span></div>
        <div className="stat"><span className="stat-label">Scoring weights (must total 1)</span>
          <span className={`stat-value ${Math.abs(Number(b.criteria_weight_total) - 1) > 0.01 ? 'text-bad' : ''}`}>{b.criteria_weight_total ?? 0} / 1</span></div>
        <div className="stat"><span className="stat-label">Repetitions</span><span className="stat-value">{b.repetitions}</span></div>
        <div className="stat"><span className="stat-label">Runs</span><span className="stat-value">{b.run_count}</span></div>
      </div>

      <div className="grid-2">
        <Card title={`Competing agents (${b.participants.length})`}>
          <DataTable
            columns={[{ key: 'display_name', label: 'Version' }, { key: 'adapter_type', label: 'Adapter' },
              { key: 'is_active', label: 'Active' }, ...(canWrite ? [{ key: 'x', label: '' }] : [])]}
            rows={b.participants}
            render={{
              display_name: (v, r) => <><Swatch id={r.version_id} />{v}</>,
              adapter_type: (v) => <Badge>{v}</Badge>,
              x: (_, r) => <button className="btn small ghost" disabled={busy}
                onClick={() => act(() => api.del(`/benchmarks/${id}/participants/${r.version_id}${q}`))}>Remove</button>,
            }}
          />
          {canWrite && b.eligible_versions.length > 0 && (
            <div className="inline-form">
              <select id="addp" defaultValue="">
                <option value="" disabled>Add a version of the same task…</option>
                {b.eligible_versions.map((v) => <option key={v.version_id} value={v.version_id}>{v.display_name}</option>)}
              </select>
              <button className="btn small" disabled={busy} onClick={() => {
                const v = document.getElementById('addp').value
                if (v) act(() => api.post(`/benchmarks/${id}/participants${q}`, { version_id: Number(v) }), 'Participant added.')
              }}>Add</button>
            </div>
          )}
        </Card>

        <Card title="Scoring rules (how each answer is marked)">
          <DataTable
            columns={[{ key: 'name', label: 'Rule' }, { key: 'weight', label: 'Weight' },
              { key: 'scale', label: 'Scale' }, { key: 'scoring_method', label: 'Scoring' },
              ...(canWrite ? [{ key: 'x', label: '' }] : [])]}
            rows={b.criteria}
            render={{
              name: (v, r) => <span title={r.description}>{v}</span>,
              weight: (v) => fmt.pct(v),
              scale: (_, r) => `${Number(r.min_score)}–${Number(r.max_score)}`,
              x: (_, r) => <button className="btn small ghost" disabled={busy}
                onClick={() => act(() => api.del(`/benchmarks/${id}/criteria/${r.criterion_id}${q}`))}>Delete</button>,
            }}
          />
          {canWrite && (
            <form className="inline-form" onSubmit={addCrit}>
              <input required placeholder="Criterion name" value={crit.name} onChange={(e) => setCrit({ ...crit, name: e.target.value })} />
              <input type="number" step="0.05" min="0.01" max="1" value={crit.weight} onChange={(e) => setCrit({ ...crit, weight: e.target.value })} />
              <select value={crit.scoring_method} onChange={(e) => setCrit({ ...crit, scoring_method: e.target.value })}>
                <option>auto</option><option>human</option><option>hybrid</option>
              </select>
              <button className="btn small" disabled={busy}>Add</button>
            </form>
          )}
          <p className="muted small">Auto-scored criterion names for this task: {b.auto_criteria.join(', ')}.
            Other names are scored by a human reviewer.</p>
        </Card>
      </div>

      <Card title={`Example jobs / test cases (${b.test_cases.length})`}>
        <DataTable
          columns={[{ key: 'case_number', label: '#' }, { key: 'title', label: 'Title' }, { key: 'difficulty', label: 'Difficulty' },
            { key: 'input_payload', label: 'Input given to every agent (JSONB)' }, ...(canWrite ? [{ key: 'x', label: '' }] : [])]}
          rows={b.test_cases}
          render={{
            difficulty: (v) => <Badge>{v}</Badge>,
            input_payload: (v) => <details><summary>{caseLabel(v)}</summary><pre>{JSON.stringify(v, null, 2)}</pre></details>,
            x: (_, r) => <button className="btn small ghost" disabled={busy}
              onClick={() => act(() => api.del(`/benchmarks/${id}/test-cases/${r.test_case_id}${q}`))}>Delete</button>,
          }}
        />
        {canWrite && (
          <form className="form" onSubmit={addCase}>
            <label>Title<input required minLength={2} value={tc.title} onChange={(e) => setTc({ ...tc, title: e.target.value })} /></label>
            <label>Difficulty
              <select value={tc.difficulty} onChange={(e) => setTc({ ...tc, difficulty: e.target.value })}>
                <option>easy</option><option>medium</option><option>hard</option>
              </select>
            </label>
            <label className="wide">Input payload (JSON)
              <textarea rows={8} value={payloadText} onChange={(e) => setTc({ ...tc, payload: e.target.value })} />
            </label>
            <div className="wide"><button className="btn" disabled={busy}>Add test case</button></div>
          </form>
        )}
      </Card>

      <Card title="Past runs of this test">
        <DataTable
          columns={[{ key: 'run_id', label: '#' }, { key: 'triggered_by', label: 'By' }, { key: 'status', label: 'Status' },
            { key: 'result_count', label: 'Results' }, { key: 'error_count', label: 'Errors' },
            { key: 'total_cost_usd', label: 'Cost' }, { key: 'notes', label: 'Notes' }, { key: 'started_at', label: 'Started' }]}
          rows={b.runs}
          render={{
            run_id: (v, r) => r.status === 'completed' ? <Link to={`/runs/${v}`}>#{v}</Link> : `#${v}`,
            status: (v) => <Badge>{v}</Badge>, total_cost_usd: fmt.usd, started_at: fmt.date,
          }}
          empty="No runs yet"
        />
      </Card>
    </>
  )
}
