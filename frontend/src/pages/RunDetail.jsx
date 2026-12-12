import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar,
  RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api, fmt } from '../api.js'
import { useUser } from '../App.jsx'
import { Badge, Card, colorFor, DataTable, Loading, Swatch, useAction, useLoad } from '../components.jsx'

const FACTORS = [
  ['quality', 'Quality', '#8b5cf6'],
  ['cost', 'Low cost', '#22c55e'],
  ['latency', 'Speed', '#06b6d4'],
  ['success', 'Reliability', '#f59e0b'],
]

export default function RunDetail() {
  const { id } = useParams()
  const { data: run, error, reload } = useLoad(`/runs/${id}`)
  const { data: results, reload: reloadResults } = useLoad(`/runs/${id}/results`)
  const { data: presets } = useLoad('/presets')
  if (!run) return <Loading error={error} />

  return (
    <>
      <div className="page-head">
        <div>
          <Link to="/runs" className="muted small">← Runs</Link>
          <h1>Run #{run.run_id} <Badge>{run.status}</Badge></h1>
          <p className="muted">
            <Link to={`/benchmarks/${run.benchmark_id}`}>{run.benchmark_name}</Link> · by {run.triggered_by} ·{' '}
            {fmt.date(run.started_at)} · {run.result_count} results · {run.error_count} errors · {fmt.usd(run.total_cost_usd)} total
            {run.notes ? ` · “${run.notes}”` : ''}
          </p>
        </div>
      </div>

      {presets && run.metrics.length >= 2 && (
        <ComparePanel run={run} presets={presets} onSaved={reload} />
      )}

      <MetricCharts metrics={run.metrics} />

      <div className="grid-2">
        <CriteriaRadar rows={run.criteria} />
        <Card title="Normalized metrics (view v_run_normalized_metrics)">
          <DataTable
            columns={[{ key: 'display_name', label: 'Agent' }, { key: 'norm_quality', label: 'Quality' },
              { key: 'norm_cost', label: 'Cost' }, { key: 'norm_latency', label: 'Latency' },
              { key: 'norm_success', label: 'Success' }, { key: 'rank_quality', label: 'Rank Q' },
              { key: 'rank_cost', label: 'Rank $' }]}
            rows={run.metrics}
            render={{ display_name: (v, r) => <><Swatch id={r.version_id} />{v}</> }}
          />
          <p className="muted small">0–1 within this run, 1 = best. Cost and latency are inverted (cheaper/faster = higher).</p>
        </Card>
      </div>

      <SavedComparisons list={run.comparisons} />
      {results && <ResultsTable results={results} onChanged={() => { reloadResults(); reload() }} />}
    </>
  )
}

/* ---------- Priority sliders + live ranking ---------- */
function ComparePanel({ run, presets, onSaved }) {
  const { userId, canWrite } = useUser() || {}
  const [weights, setWeights] = useState(presets.balanced)
  const [preview, setPreview] = useState(null)
  const { busy, run: act, Message } = useAction()

  useEffect(() => {
    const t = setTimeout(() => {
      api.post(`/runs/${run.run_id}/preview`, { user_id: userId, weights })
        .then(setPreview).catch(() => setPreview(null))
    }, 150)
    return () => clearTimeout(t)
  }, [weights, run.run_id, userId])

  const total = Object.values(weights).reduce((a, b) => a + Number(b), 0)
  const save = () => act(() => api.post(`/runs/${run.run_id}/compare`, { user_id: userId, weights }),
    'Comparison saved to tables comparisons + comparison_rankings.').then((r) => r && onSaved())

  const chartData = preview?.rankings.map((r) => ({ name: r.display_name, ...r.contributions }))

  return (
    <Card title="What matters to you?" className="highlight"
      actions={<div className="presets">{Object.keys(presets).map((k) => (
        <button key={k} className="btn small ghost" onClick={() => setWeights(presets[k])}>{k.replace('_', ' ')}</button>))}</div>}>
      <div className="compare">
        <div className="sliders">
          {FACTORS.map(([k, label, color]) => (
            <label key={k} className="slider">
              <span><i style={{ background: color }} />{label}</span>
              <input type="range" min="0" max="1" step="0.05" value={weights[k]}
                onChange={(e) => setWeights({ ...weights, [k]: Number(e.target.value) })} />
              <b>{total > 0 ? Math.round((weights[k] / total) * 100) : 0}%</b>
            </label>
          ))}
          <p className="muted small">Weights are normalized to sum to 100%.</p>
          {canWrite && <button className="btn" disabled={busy || !preview} onClick={save}>Save this comparison</button>}
          <Message />
        </div>
        <div className="ranking">
          {preview ? (
            <>
              <ol className="rank-list">
                {preview.rankings.map((r) => (
                  <li key={r.version_id} className={r.rank === 1 ? 'winner' : ''}>
                    <span className="rank">#{r.rank}</span>
                    <span className="rname"><Swatch id={r.version_id} />{r.display_name}</span>
                    <span className="rscore">{r.weighted_score.toFixed(3)}</span>
                  </li>
                ))}
              </ol>
              <ResponsiveContainer width="100%" height={40 + 34 * chartData.length}>
                <BarChart data={chartData} layout="vertical" margin={{ left: 20, right: 10 }}>
                  <XAxis type="number" domain={[0, 1]} hide />
                  <YAxis type="category" dataKey="name" width={130} />
                  <Tooltip formatter={(v) => Number(v).toFixed(3)} />
                  {FACTORS.map(([k, label, color]) => (
                    <Bar key={k} dataKey={k} name={label} stackId="s" fill={color} />))}
                </BarChart>
              </ResponsiveContainer>
              <p className="explanation">{preview.explanation}</p>
            </>
          ) : <div className="loading">Calculating…</div>}
        </div>
      </div>
    </Card>
  )
}

/* ---------- Four headline metrics ---------- */
function MetricCharts({ metrics }) {
  const charts = [
    ['avg_quality', 'Avg quality (/10) ↑', (v) => Number(v).toFixed(2)],
    ['avg_cost_usd', 'Avg cost per task ↓', fmt.usd],
    ['avg_latency_ms', 'Avg latency ↓', fmt.ms],
    ['success_rate', 'Success rate ↑', fmt.pct],
  ]
  const data = metrics.map((m) => ({ ...m, avg_quality: +m.avg_quality, avg_cost_usd: +m.avg_cost_usd,
    avg_latency_ms: +m.avg_latency_ms, success_rate: +m.success_rate }))
  return (
    <div className="grid-4">
      {charts.map(([key, title, f]) => (
        <Card key={key} title={title}>
          <ResponsiveContainer width="100%" height={180}>
            <BarChart data={data} margin={{ top: 5, right: 5, left: -10, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="display_name" tick={false} />
              <YAxis tickFormatter={(v) => (key === 'avg_cost_usd' ? v.toFixed(4) : key === 'success_rate' ? `${v * 100}%` : v)} width={52} />
              <Tooltip formatter={(v) => f(v)} />
              <Bar dataKey={key} name={title} radius={[4, 4, 0, 0]}>
                {data.map((r) => <Cell key={r.version_id} fill={colorFor(r.version_id)} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
      ))}
    </div>
  )
}

function CriteriaRadar({ rows }) {
  const { data, agents } = useMemo(() => {
    const byCrit = {}
    const agents = {}
    rows.forEach((r) => {
      byCrit[r.criterion_name] ??= { criterion: r.criterion_name }
      byCrit[r.criterion_name][r.display_name] = Number(r.avg_score)
      agents[r.display_name] = r.version_id
    })
    return { data: Object.values(byCrit), agents }
  }, [rows])
  return (
    <Card title="Score per criterion (view v_criterion_breakdown)">
      <ResponsiveContainer width="100%" height={300}>
        <RadarChart data={data} outerRadius="70%">
          <PolarGrid />
          <PolarAngleAxis dataKey="criterion" tick={{ fontSize: 12 }} />
          <PolarRadiusAxis domain={[0, 10]} tick={false} />
          {Object.entries(agents).map(([name, vid]) => (
            <Radar key={name} name={name} dataKey={name} stroke={colorFor(vid)} fill={colorFor(vid)} fillOpacity={0.12} />))}
          <Legend />
          <Tooltip />
        </RadarChart>
      </ResponsiveContainer>
    </Card>
  )
}

function SavedComparisons({ list }) {
  if (!list.length) return null
  return (
    <Card title="Saved recommendations for this run">
      <DataTable
        columns={[{ key: 'comparison_id', label: '#' }, { key: 'recommended_agent', label: 'Recommended' },
          { key: 'winner_score', label: 'Score' }, { key: 'w', label: 'Q / $ / Speed / Success' },
          { key: 'requested_by', label: 'By' }, { key: 'explanation', label: 'Why' }]}
        rows={list}
        render={{
          recommended_agent: (v, r) => <><Swatch id={r.recommended_version_id} /><b>{v}</b></>,
          w: (_, r) => [r.weight_quality, r.weight_cost, r.weight_latency, r.weight_success].map((x) => fmt.pct(x)).join(' / '),
          explanation: (v) => <span className="small">{v}</span>,
        }}
      />
    </Card>
  )
}

/* ---------- Every result, with human review ---------- */
function ResultsTable({ results, onChanged }) {
  const { userId, canWrite } = useUser() || {}
  const [agent, setAgent] = useState('all')
  const [open, setOpen] = useState(null)
  const { busy, run, Message } = useAction()
  const agents = [...new Set(results.map((r) => r.display_name))]
  const rows = agent === 'all' ? results : results.filter((r) => r.display_name === agent)

  const override = (r, s) => {
    const v = window.prompt(`Human score for "${s.criterion}" (0–${Number(s.max)}):`, s.score)
    if (v == null) return
    run(() => api.put(`/results/${r.result_id}/scores`, {
      criterion_id: s.criterion_id, score: Number(v), scorer_user_id: userId, comment: 'human review',
    }), 'Score updated (UPSERT on quality_scores). Weighted quality recalculated by the view.').then(onChanged)
  }

  return (
    <Card title={`Results (${rows.length})`}
      actions={<select value={agent} onChange={(e) => setAgent(e.target.value)}>
        <option value="all">All agents</option>{agents.map((a) => <option key={a}>{a}</option>)}
      </select>}>
      <Message />
      <DataTable
        columns={[{ key: 'case_number', label: 'Case' }, { key: 'display_name', label: 'Agent' },
          { key: 'status', label: 'Status' }, { key: 'quality_score', label: 'Quality' },
          { key: 'latency_ms', label: 'Latency' }, { key: 'estimated_cost_usd', label: 'Cost' },
          { key: 'tokens', label: 'Tokens in/out' }, { key: 'detail', label: '' }]}
        rows={rows}
        render={{
          case_number: (v, r) => <span title={r.test_case}>#{v} <Badge>{r.difficulty}</Badge></span>,
          display_name: (v, r) => <><Swatch id={r.version_id} />{v}</>,
          status: (v) => <Badge>{v}</Badge>,
          quality_score: (v) => (v == null ? '—' : <b>{Number(v).toFixed(2)}</b>),
          latency_ms: fmt.ms, estimated_cost_usd: fmt.usd,
          tokens: (_, r) => `${r.input_tokens} / ${r.output_tokens}`,
          detail: (_, r) => (
            <button className="btn small ghost" onClick={() => setOpen(open === r.result_id ? null : r.result_id)}>
              {open === r.result_id ? 'Hide' : 'View'}
            </button>),
        }}
      />
      {open && (() => {
        const r = results.find((x) => x.result_id === open)
        return (
          <div className="result-detail">
            <div>
              <h4>{r.display_name} · case #{r.case_number}: {r.test_case}</h4>
              {r.output_text ? <pre className="email">{r.output_text}</pre> : <div className="alert">{r.error_message}</div>}
            </div>
            <div>
              <h4>Criterion scores</h4>
              <table className="mini">
                <tbody>
                  {(r.scores || []).map((s) => (
                    <tr key={s.criterion_id}>
                      <td>{s.criterion}</td>
                      <td><b>{Number(s.score).toFixed(1)}</b>/{Number(s.max)}</td>
                      <td><Badge>{s.scored_by}</Badge></td>
                      <td>{canWrite && <button className="btn small ghost" disabled={busy} onClick={() => override(r, s)}>Edit</button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!r.scores && <p className="muted">Not scored (agent did not succeed).</p>}
            </div>
          </div>
        )
      })()}
    </Card>
  )
}
