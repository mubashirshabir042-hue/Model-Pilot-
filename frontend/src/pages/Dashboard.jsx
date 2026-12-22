import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt } from '../api.js'
import Icon from '../icons.jsx'
import {
  Badge, Card, colorFor, Donut, Gauge, KpiCard, Loading, OUTCOMES, Progress, Swatch, useLoad,
} from '../components.jsx'

const TASK_COLORS = ['#0d9488', '#0ea5e9', '#f59e0b', '#f43f5e', '#8b5cf6', '#22c55e']
const METRICS = [
  ['outcomes', 'Worked / failed'],
  ['avg_quality', 'Quality'],
  ['success_rate', 'Reliability'],
  ['avg_cost_usd', 'Cost'],
  ['avg_latency_ms', 'Speed'],
]
const METRIC_FMT = {
  avg_quality: (v) => Number(v).toFixed(2),
  success_rate: fmt.pct,
  avg_cost_usd: fmt.usd,
  avg_latency_ms: fmt.ms,
}

const num = (v) => Number(v ?? 0)
const weighted = (rows, key) => {
  const n = rows.reduce((a, r) => a + num(r.results), 0)
  return n ? rows.reduce((a, r) => a + num(r[key]) * num(r.results), 0) / n : null
}

export function timeAgo(v) {
  const s = (Date.now() - new Date(v).getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

export default function Dashboard() {
  const { data, error } = useLoad('/stats')
  const [task, setTask] = useState('all')
  const [metric, setMetric] = useState('avg_quality')

  const view = useMemo(() => {
    if (!data) return null
    const tasks = [...new Set([...data.run_trend.map((r) => r.task_name), ...data.leaderboard.map((r) => r.task_name)])]
    const inScope = (t) => task === 'all' || t === task
    const runs = data.run_trend.filter((r) => inScope(r.task_name))
    const last = runs.at(-1)
    const prev = runs.at(-2)
    const recs = data.recommendations.filter((r) => inScope(r.task_name))
      .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
    return {
      tasks, runs, last, prev,
      rec: recs[0] ?? null,
      leaders: data.leaderboard.filter((r) => inScope(r.task_name)).slice(0, 8),
      totals: {
        results: runs.reduce((a, r) => a + num(r.results), 0),
        spend: runs.reduce((a, r) => a + num(r.total_cost_usd), 0),
        quality: weighted(runs, 'avg_quality'),
        success: weighted(runs, 'success_rate'),
        cost: weighted(runs, 'avg_cost_usd'),
        latency: weighted(runs, 'avg_latency_ms'),
      },
      outcomes: OUTCOMES.map(([k, name, color]) => ({ name, color, value: runs.reduce((a, r) => a + num(r[k]), 0) })),
    }
  }, [data, task])

  if (!data) return <Loading error={error} />
  const { runs, totals, rec } = view
  const series = (k) => runs.map((r) => num(r[k]))
  const done = data.setup.filter((s) => s.done).length

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Welcome to ModelPilot</h1>
          <p className="muted">ModelPilot gives several AI agents the same job, scores every answer, and tells you
            which agent is best for your needs: the highest quality, the lowest cost or the fastest.</p>
        </div>
        <div className="head-actions">
          <span className="chip"><Icon name="benchmarks" size={14} />{data.counts.active_benchmarks} tests ready to run</span>
          <Link className="btn" to="/benchmarks"><Icon name="play" size={15} />Run a test</Link>
        </div>
      </div>

      <div className="howto">
        <Link className="step" to="/benchmarks">
          <span className="step-no">1</span>
          <div><b>Pick a test</b><span>A test (benchmark) is a set of example jobs, like 4 customer emails to answer.</span></div>
        </Link>
        <Link className="step" to="/benchmarks">
          <span className="step-no">2</span>
          <div><b>Run it</b><span>Every agent gets exactly the same jobs. Each answer is scored automatically out of 10.</span></div>
        </Link>
        <Link className="step" to="/runs">
          <span className="step-no">3</span>
          <div><b>See the winner</b><span>Compare quality, cost and speed, then choose what matters most to you.</span></div>
        </Link>
      </div>

      <h3 style={{ marginTop: 6 }}>Results so far</h3>

      <div className="segmented" role="tablist" aria-label="Task filter">
        <button className={task === 'all' ? 'on' : ''} onClick={() => setTask('all')}>All task types</button>
        {view.tasks.map((t) => (
          <button key={t} className={task === t ? 'on' : ''} onClick={() => setTask(t)}>{t}</button>
        ))}
      </div>

      <div className="kpis">
        <KpiCard label="Tests run" value={runs.length} color="#0d9488" icon={<Icon name="runs" size={16} />}
          hint={`${totals.results} answers scored`} spark={series('results')} />
        <KpiCard label="Average quality" value={fmt.num(totals.quality)} color="#8b5cf6" icon={<Icon name="star" size={16} />}
          hint="score out of 10"
          spark={series('avg_quality')} />
        <KpiCard label="Answers that worked" value={fmt.pct(totals.success)} color="#10b981" icon={<Icon name="shield" size={16} />}
          hint="no failure or time-out"
          spark={series('success_rate')} />
        <KpiCard label="Cost per answer" value={fmt.usd(totals.cost)} color="#0ea5e9" icon={<Icon name="coin" size={16} />}
          hint="average, in US dollars"
          spark={series('avg_cost_usd')} />
        <KpiCard label="Waiting time" value={fmt.ms(totals.latency)} color="#06b6d4" icon={<Icon name="clock" size={16} />}
          hint="average time to answer"
          spark={series('avg_latency_ms')} />
        <KpiCard label="Total spent" value={fmt.usd(totals.spend)} color="#f59e0b" icon={<Icon name="bolt" size={16} />}
          hint="all tests together" spark={series('total_cost_usd')} />
      </div>

      <div className="overview-grid">
        <TrendCard runs={runs} tasks={view.tasks} metric={metric} setMetric={setMetric} />
        <Card title="Your checklist">
          <div className="setup-bar"><Progress value={done} max={data.setup.length} /></div>
          <div className="setup-count">{done}/{data.setup.length} complete</div>
          <ul className="checklist">
            {data.setup.map((s) => (
              <li key={s.key} className={s.done ? 'done' : ''}>
                <Link to={s.link}>
                  <span className="box">{s.done && <Icon name="check" size={12} />}</span>
                  <span><b>{s.title}</b><small>{s.hint}</small></span>
                  {!s.done && <Icon name="chevron" size={15} className="chev" />}
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="overview-row">
        <Card title="What happened to each answer">
          <Donut items={view.outcomes} total={totals.results} label="Answers" />
        </Card>

        <Card title="Latest winner" className="highlight"
          actions={rec && <Link className="btn small ghost" to={`/runs/${rec.run_id}`}>See details</Link>}>
          {rec ? (
            <div className="rec">
              <div className="rec-hero">
                <Gauge value={rec.winner_score} label="overall score (0-1)" size={140} />
                <div className="rec-text">
                  <div className="muted small">{rec.benchmark_name}</div>
                  <div className="rec-name"><Icon name="trophy" size={20} />{rec.recommended_agent}</div>
                  <div className="weights">
                    <Badge>{`Quality ${fmt.pct(rec.weight_quality)}`}</Badge>
                    <Badge>{`Low cost ${fmt.pct(rec.weight_cost)}`}</Badge>
                    <Badge>{`Speed ${fmt.pct(rec.weight_latency)}`}</Badge>
                    <Badge>{`Reliability ${fmt.pct(rec.weight_success)}`}</Badge>
                  </div>
                  <div className="muted small" style={{ marginTop: 6 }}>Chosen by {rec.requested_by} · {timeAgo(rec.created_at)}</div>
                </div>
              </div>
              <p className="small">{rec.explanation}</p>
            </div>
          ) : <div className="empty">No winner picked for this task type yet.</div>}
        </Card>

        <Card title="Recent activity" actions={<Link className="small" to="/runs">View all runs</Link>}>
          <Activity items={data.activity} />
        </Card>
      </div>

      <Card title="Best agents so far" actions={<span className="db-note">from the database view v_agent_overall_performance</span>}>
        <Leaders rows={view.leaders} />
      </Card>
    </>
  )
}

function TrendCard({ runs, tasks, metric, setMetric }) {
  const byRun = Object.fromEntries(runs.map((r) => [`#${r.run_id}`, r]))
  const data = runs.map((r) => {
    const row = { run: `#${r.run_id}` }
    if (metric === 'outcomes') OUTCOMES.forEach(([k]) => { row[k] = num(r[k]) })
    else row[r.task_name] = num(r[metric])
    return row
  })
  const shownTasks = tasks.filter((t) => runs.some((r) => r.task_name === t))
  const areas = metric === 'outcomes'
    ? OUTCOMES.map(([k, name, color]) => ({ key: k, name, color, stack: 's' }))
    : shownTasks.map((t) => ({ key: t, name: t, color: TASK_COLORS[tasks.indexOf(t) % TASK_COLORS.length] }))
  const f = METRIC_FMT[metric] ?? ((v) => v)

  return (
    <Card title="How results changed, test by test" actions={
      <div className="segmented">
        {METRICS.map(([k, label]) => (
          <button key={k} className={metric === k ? 'on' : ''} onClick={() => setMetric(k)}>{label}</button>
        ))}
      </div>}>
      {runs.length === 0 ? <div className="empty">No tests have been run yet.</div> : (
        <>
          <ResponsiveContainer width="100%" height={270}>
            <AreaChart data={data} margin={{ top: 10, right: 10, left: -6, bottom: 0 }}>
              <defs>
                {areas.map((a) => (
                  <linearGradient key={a.key} id={`tg-${a.key.replace(/\W/g, '')}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={a.color} stopOpacity={0.45} />
                    <stop offset="100%" stopColor={a.color} stopOpacity={0.02} />
                  </linearGradient>
                ))}
              </defs>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="run" tickLine={false} />
              <YAxis tickLine={false} axisLine={false} width={56}
                domain={metric === 'avg_quality' ? [0, 10] : metric === 'success_rate' ? [0, 1] : [0, 'auto']}
                tickFormatter={(v) => (metric === 'outcomes' ? v : metric === 'avg_cost_usd' ? `$${v.toFixed(4)}`
                  : metric === 'success_rate' ? `${Math.round(v * 100)}%` : metric === 'avg_latency_ms' ? fmt.ms(v) : v)} />
              <Tooltip
                labelFormatter={(l) => `Test run ${l} · ${byRun[l]?.benchmark_name ?? ''}`}
                formatter={(v, name) => [metric === 'outcomes' ? v : f(v), name]} />
              {areas.map((a) => (
                <Area key={a.key} type="monotone" dataKey={a.key} name={a.name} stackId={a.stack} connectNulls
                  stroke={a.color} strokeWidth={2} fill={`url(#tg-${a.key.replace(/\W/g, '')})`}
                  dot={{ r: 3, strokeWidth: 0, fill: a.color }} activeDot={{ r: 5 }} />
              ))}
            </AreaChart>
          </ResponsiveContainer>
          <div className="chart-legend">
            {areas.map((a) => <span key={a.key}><i style={{ background: a.color }} />{a.name}</span>)}
          </div>
        </>
      )}
    </Card>
  )
}

const ACTIVITY_ICON = { run: 'play', comparison: 'scale', review: 'pen', agent: 'agents' }

function Activity({ items }) {
  if (!items.length) return <div className="empty">Nothing yet.</div>
  return (
    <ul className="activity">
      {items.slice(0, 6).map((a, i) => (
        <li key={i}>
          <Link to={a.link}>
            <span className="a-icon"><Icon name={ACTIVITY_ICON[a.kind] ?? 'layers'} size={16} /></span>
            <span><b>{a.text}</b><small>{a.actor} · {timeAgo(a.at)}{a.detail ? ` · ${a.detail}` : ''}</small></span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

function Leaders({ rows }) {
  if (!rows.length) return <div className="empty">No completed runs yet.</div>
  return (
    <div className="table-wrap">
      <table className="leaders">
        <thead>
          <tr><th>#</th><th>Agent</th><th>Task type</th><th>Quality (out of 10)</th><th>Worked</th>
            <th>Cost per answer</th><th>Waiting time</th><th>Tests</th></tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.version_id}>
              <td><span className={`rankno ${i === 0 ? 'gold' : ''}`}>{i + 1}</span></td>
              <td><Swatch id={r.version_id} /><b>{r.display_name}</b></td>
              <td><span className="muted">{r.task_name}</span></td>
              <td><div className="qbar"><Progress value={r.avg_quality} max={10} color={colorFor(r.version_id)} /><b>{fmt.num(r.avg_quality)}</b></div></td>
              <td>{fmt.pct(r.success_rate)}</td>
              <td>{fmt.usd(r.avg_cost_usd)}</td>
              <td>{fmt.ms(r.avg_latency_ms)}</td>
              <td>{r.runs}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
