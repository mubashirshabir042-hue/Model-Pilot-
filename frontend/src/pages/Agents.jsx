import { useState } from 'react'
import { api, fmt } from '../api.js'
import { useUser } from '../App.jsx'
import { Badge, Card, DataTable, Loading, Swatch, useAction, useLoad } from '../components.jsx'

const EMPTY = { name: '', provider: '', description: '', task_id: 1, version_label: 'v1.0',
  adapter_type: 'http', endpoint_url: '', model_name: '', cin: 0, cout: 0 }

export default function Agents() {
  const { userId, canWrite } = useUser() || {}
  const { data, error, reload } = useLoad('/agents')
  const { data: tasks } = useLoad('/tasks')
  const [form, setForm] = useState(EMPTY)
  const { busy, run, Message } = useAction()
  if (!data) return <Loading error={error} />

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const submit = async (e) => {
    e.preventDefault()
    const r = await run(() => api.post('/agents', {
      task_id: Number(form.task_id), created_by: userId, name: form.name, provider: form.provider,
      description: form.description || null,
      version: {
        version_label: form.version_label, adapter_type: form.adapter_type,
        endpoint_url: form.endpoint_url || null, model_name: form.model_name || null,
        cost_per_1k_input_tokens: Number(form.cin), cost_per_1k_output_tokens: Number(form.cout),
      },
    }), 'Agent registered.')
    if (r) { setForm(EMPTY); reload() }
  }
  const toggle = (row) => run(() => api.patch(`/versions/${row.version_id}?user_id=${userId}`,
    { is_active: !row.is_active })).then(reload)

  return (
    <>
      <div className="page-head">
        <h1>Agents</h1>
        <p className="muted">Registered agents and their versions (tables <code>agents</code> 1—N <code>agent_versions</code>).</p>
      </div>
      {!data.llm_available && (
        <div className="notice">The LiveLLM agents (real Claude models) are inactive: add <code>ANTHROPIC_API_KEY</code> to <code>.env</code> to benchmark a real model.</div>
      )}
      {!data.groq_available && (
        <div className="notice">Groq Mailer (real gpt-oss-120b model on Groq) is inactive: add <code>GROQ_API_KEY</code> to <code>.env</code> and rerun <code>setup_db.py</code>.</div>
      )}
      <Message />
      <Card>
        <DataTable
          columns={[{ key: 'display_name', label: 'Agent version' }, { key: 'provider', label: 'Provider' },
            { key: 'task_name', label: 'Task' }, { key: 'adapter_type', label: 'Adapter' },
            { key: 'cost_per_1k_output_tokens', label: '$/1k out' }, { key: 'avg_quality', label: 'Avg quality' },
            { key: 'avg_cost_usd', label: 'Avg cost' }, { key: 'avg_latency_ms', label: 'Avg latency' },
            { key: 'success_rate', label: 'Success' }, { key: 'benchmark_count', label: 'Benchmarks' },
            { key: 'is_active', label: 'Active' }]}
          rows={data.agents}
          render={{
            display_name: (v, r) => (
              <span title={r.description}><Swatch id={r.version_id} />{v}</span>),
            adapter_type: (v) => <Badge>{v}</Badge>,
            cost_per_1k_output_tokens: (v) => `$${Number(v).toFixed(4)}`,
            avg_quality: (v) => fmt.num(v), avg_cost_usd: fmt.usd, avg_latency_ms: fmt.ms, success_rate: fmt.pct,
            is_active: (v, r) => (
              <button className="btn small ghost" disabled={!canWrite || busy} onClick={() => toggle(r)}>
                {v ? 'Active' : 'Inactive'}
              </button>),
          }}
        />
      </Card>

      {canWrite && (
        <Card title="Register a new agent">
          <form className="form" onSubmit={submit}>
            <label>Name<input required value={form.name} onChange={set('name')} /></label>
            <label>Provider<input required value={form.provider} onChange={set('provider')} /></label>
            <label>Task
              <select value={form.task_id} onChange={set('task_id')}>
                {tasks?.map((t) => <option key={t.task_id} value={t.task_id}>{t.name}</option>)}
              </select>
            </label>
            <label>Version<input required value={form.version_label} onChange={set('version_label')} /></label>
            <label>Adapter
              <select value={form.adapter_type} onChange={set('adapter_type')}>
                <option value="http">http — agent you host</option>
                <option value="llm">llm — Claude or Groq model</option>
                <option value="recorded">recorded — manual results</option>
                <option value="simulated">simulated</option>
              </select>
            </label>
            {form.adapter_type === 'http' && (
              <label>Endpoint URL<input required type="url" value={form.endpoint_url} onChange={set('endpoint_url')} /></label>)}
            {form.adapter_type === 'llm' && (
              <label>Model<input required placeholder="claude-opus-5-5" value={form.model_name} onChange={set('model_name')} /></label>)}
            <label>$ / 1k input tokens<input type="number" step="0.0001" min="0" value={form.cin} onChange={set('cin')} /></label>
            <label>$ / 1k output tokens<input type="number" step="0.0001" min="0" value={form.cout} onChange={set('cout')} /></label>
            <label className="wide">Description<input value={form.description} onChange={set('description')} /></label>
            <div className="wide"><button className="btn" disabled={busy}>Register agent</button></div>
          </form>
        </Card>
      )}
    </>
  )
}
