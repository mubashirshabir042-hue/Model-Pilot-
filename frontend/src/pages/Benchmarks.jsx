import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmt } from '../api.js'
import { useUser } from '../App.jsx'
import { Badge, Card, DataTable, Loading, useAction, useLoad } from '../components.jsx'

export default function Benchmarks() {
  const { userId, canWrite } = useUser() || {}
  const { data, error, reload } = useLoad('/benchmarks')
  const { data: projects } = useLoad('/projects')
  const { data: tasks, reload: reloadTasks } = useLoad('/tasks')
  const [task, setTask] = useState({ name: '', description: '', output_type: 'text' })
  const [form, setForm] = useState({ name: '', goal: '', project_id: 1, task_id: 1, repetitions: 1, timeout_seconds: 30 })
  const { busy, run, Message } = useAction()
  if (!data) return <Loading error={error} />
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    const r = await run(() => api.post(`/benchmarks?user_id=${userId}`, {
      ...form, project_id: Number(form.project_id), task_id: Number(form.task_id),
      repetitions: Number(form.repetitions), timeout_seconds: Number(form.timeout_seconds),
    }), 'Benchmark created as draft. Add test cases, criteria and participants, then activate it.')
    if (r) reload()
  }
  const addTask = async (e) => {
    e.preventDefault()
    const r = await run(() => api.post(`/tasks?user_id=${userId}`, { ...task, description: task.description || null }),
      'Task category added. Register agents for it, then create a benchmark.')
    if (r) { setTask({ name: '', description: '', output_type: 'text' }); reloadTasks() }
  }

  return (
    <>
      <div className="page-head">
        <h1>Benchmarks</h1>
        <p className="muted">A benchmark = task + test cases + weighted criteria + participating agent versions.</p>
      </div>
      <Message />
      <Card>
        <DataTable
          columns={[{ key: 'name', label: 'Benchmark' }, { key: 'project_name', label: 'Project' },
            { key: 'task_name', label: 'Task' }, { key: 'status', label: 'Status' },
            { key: 'test_case_count', label: 'Test cases' }, { key: 'criteria_count', label: 'Criteria' },
            { key: 'criteria_weight_total', label: 'Σ weights' }, { key: 'participant_count', label: 'Agents' },
            { key: 'run_count', label: 'Runs' }, { key: 'last_run_at', label: 'Last run' }]}
          rows={data}
          render={{
            name: (v, r) => <Link to={`/benchmarks/${r.benchmark_id}`}>{v}</Link>,
            status: (v) => <Badge>{v}</Badge>,
            criteria_weight_total: (v) => (
              <span className={Math.abs(Number(v) - 1) > 0.01 ? 'text-bad' : ''}>{v ?? '0'}</span>),
            last_run_at: fmt.date,
          }}
        />
      </Card>
      {canWrite && (
        <Card title="New benchmark">
          <form className="form" onSubmit={submit}>
            <label>Name<input required minLength={2} value={form.name} onChange={set('name')} /></label>
            <label>Project
              <select value={form.project_id} onChange={set('project_id')}>
                {projects?.map((p) => <option key={p.project_id} value={p.project_id}>{p.name}</option>)}
              </select>
            </label>
            <label>Task
              <select value={form.task_id} onChange={set('task_id')}>
                {tasks?.map((t) => <option key={t.task_id} value={t.task_id}>{t.name}</option>)}
              </select>
            </label>
            <label>Repetitions per case<input type="number" min={1} max={10} value={form.repetitions} onChange={set('repetitions')} /></label>
            <label>Timeout (s)<input type="number" min={1} value={form.timeout_seconds} onChange={set('timeout_seconds')} /></label>
            <label className="wide">Goal<input value={form.goal} onChange={set('goal')} /></label>
            <div className="wide"><button className="btn" disabled={busy}>Create benchmark</button></div>
          </form>
        </Card>
      )}
      <Card title={`Task categories (${tasks?.length ?? 0})`}>
        <DataTable
          columns={[{ key: 'name', label: 'Task' }, { key: 'description', label: 'Description' },
            { key: 'agent_count', label: 'Agents' }, { key: 'kit', label: 'Scoring' },
            { key: 'auto_criteria', label: 'Auto-scored criteria' }]}
          rows={tasks ?? []}
          render={{
            kit: (v) => <Badge>{v === 'generic' ? 'generic' : 'dedicated'}</Badge>,
            auto_criteria: (v) => v.join(', '),
          }}
        />
        {canWrite && (
          <form className="form" onSubmit={addTask}>
            <label>New task name<input required minLength={2} value={task.name}
              onChange={(e) => setTask({ ...task, name: e.target.value })} placeholder="e.g. Product Description" /></label>
            <label>Output type
              <select value={task.output_type} onChange={(e) => setTask({ ...task, output_type: e.target.value })}>
                <option>text</option><option>json</option><option>code</option><option>label</option>
              </select>
            </label>
            <label className="wide">Description (becomes part of the prompt)<input value={task.description}
              onChange={(e) => setTask({ ...task, description: e.target.value })} /></label>
            <div className="wide"><button className="btn" disabled={busy}>Add task category</button></div>
          </form>
        )}
      </Card>
    </>
  )
}
