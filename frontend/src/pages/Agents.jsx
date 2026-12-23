import { useState } from 'react'
import { api, fmt } from '../api.js'
import { useUser } from '../App.jsx'
import { Badge, Card, DataTable, Loading, Swatch, useAction, useLoad } from '../components.jsx'

const EMPTY = { name: '', provider: '', description: '', task_id: '', version_label: 'v1.0',
  adapter_type: 'openai_compatible', endpoint_url: '', model_name: '', api_key_env: '', cin: 0, cout: 0 }

// Free online APIs that speak the OpenAI format: picking one fills in the URL and key name
const SERVICES = [
  ['Groq', 'https://api.groq.com/openai/v1', 'GROQ_API_KEY', 'llama-3.1-8b-instant'],
  ['Google AI Studio (Gemini)', 'https://generativelanguage.googleapis.com/v1beta/openai/', 'GEMINI_API_KEY', ''],
  ['OpenRouter', 'https://openrouter.ai/api/v1', 'OPENROUTER_API_KEY', 'openai/gpt-oss-120b:free'],
  ['Cerebras', 'https://api.cerebras.ai/v1', 'CEREBRAS_API_KEY', 'llama-3.3-70b'],
  ['SambaNova', 'https://api.sambanova.ai/v1', 'SAMBANOVA_API_KEY', 'Meta-Llama-3.3-70B-Instruct'],
  ['NVIDIA NIM', 'https://integrate.api.nvidia.com/v1', 'NVIDIA_API_KEY', 'meta/llama-3.3-70b-instruct'],
  ['Hugging Face', 'https://router.huggingface.co/v1', 'HF_TOKEN', 'meta-llama/Llama-3.1-8B-Instruct'],
  ['Mistral AI', 'https://api.mistral.ai/v1', 'MISTRAL_API_KEY', 'mistral-small-latest'],
]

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
      task_id: form.task_id === '' || form.adapter_type === 'openai_compatible' ? null : Number(form.task_id),
      created_by: userId, name: form.name, provider: form.provider,
      description: form.description || null,
      version: {
        version_label: form.version_label, adapter_type: form.adapter_type,
        endpoint_url: form.endpoint_url || null, model_name: form.model_name || null,
        config: form.adapter_type === 'openai_compatible' && form.api_key_env
          ? { api_key_env: form.api_key_env.trim() } : {},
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
        <div>
          <h1>Agents</h1>
          <p className="muted">The AI tools being compared. Each agent can have several versions (v1.0, v2.0 …), and each
            version is tested separately. <span className="db-note">Tables agents 1—N agent_versions.</span></p>
        </div>
      </div>
      {!data.llm_available && (
        <div className="notice">The LiveLLM agents (real Claude models) are inactive: add <code>ANTHROPIC_API_KEY</code> to <code>.env</code> to benchmark a real model.</div>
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
            {form.adapter_type !== 'openai_compatible' && (
              <label>Task
                <select value={form.task_id} onChange={set('task_id')}>
                  <option value="">Any task (general-purpose)</option>
                  {tasks?.map((t) => <option key={t.task_id} value={t.task_id}>{t.name} only</option>)}
                </select>
              </label>)}
            <label>Version<input required value={form.version_label} onChange={set('version_label')} /></label>
            <label>Adapter
              <select value={form.adapter_type} onChange={set('adapter_type')}>
                <option value="openai_compatible">Online model API (Groq, Gemini, OpenRouter…)</option>
                <option value="http">http — agent you host</option>
                <option value="llm">llm — Claude model</option>
                <option value="recorded">recorded — manual results</option>
                <option value="simulated">simulated</option>
              </select>
            </label>
            {form.adapter_type === 'http' && (
              <label>Endpoint URL<input required type="url" value={form.endpoint_url} onChange={set('endpoint_url')} /></label>)}
            {form.adapter_type === 'llm' && (
              <label>Model<input required placeholder="claude-opus-5-5" value={form.model_name} onChange={set('model_name')} /></label>)}
            {form.adapter_type === 'openai_compatible' && (<>
              <label>Service (fills the boxes)
                <select value="" onChange={(e) => {
                  const s = SERVICES[Number(e.target.value)]
                  if (s) setForm({ ...form, endpoint_url: s[1], api_key_env: s[2], model_name: form.model_name || s[3],
                    provider: form.provider || s[0] })
                }}>
                  <option value="">Choose a free service…</option>
                  {SERVICES.map((s, i) => <option key={s[0]} value={i}>{s[0]}</option>)}
                </select>
              </label>
              <label>API URL<input required type="url" placeholder="https://api.groq.com/openai/v1"
                value={form.endpoint_url} onChange={set('endpoint_url')} /></label>
              <label>Model<input required placeholder="llama-3.1-8b-instant" value={form.model_name} onChange={set('model_name')} /></label>
              <label>API key name (from .env)<input placeholder="GROQ_API_KEY" pattern="[A-Z][A-Z0-9_]*_(API_KEY|KEY|TOKEN|API_TOKEN)"
                title="The NAME of the line in .env, e.g. GROQ_API_KEY. Never paste the key itself here."
                value={form.api_key_env} onChange={(e) => setForm({ ...form, api_key_env: e.target.value.toUpperCase() })} /></label>
              <p className="muted small wide">Online models can do any task, so no task is needed: you can add this
                agent to any benchmark later. Put the key itself in the <code>.env</code> file (e.g. <code>GROQ_API_KEY=gsk_…</code>) and
                restart the backend. Free models: leave the prices at 0.</p>
            </>)}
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
