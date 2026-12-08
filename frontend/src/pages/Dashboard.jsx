import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt } from '../api.js'
import { Badge, Card, colorFor, DataTable, Loading, Stat, useLoad } from '../components.jsx'

export default function Dashboard() {
  const { data, error } = useLoad('/stats')
  if (!data) return <Loading error={error} />
  const { counts, latest_recommendation: rec, leaderboard, recent_runs } = data

  return (
    <>
      <div className="page-head">
        <h1>Overview</h1>
        <p className="muted">Same task, same inputs, transparent trade-offs between AI agents.</p>
      </div>

      <div className="stats">
        <Stat label="Agents" value={counts.agents} hint={`${counts.active_versions} active versions`} />
        <Stat label="Active benchmarks" value={counts.active_benchmarks} />
        <Stat label="Completed runs" value={counts.completed_runs} hint={`${counts.results} results stored`} />
        <Stat label="Success rate" value={fmt.pct(counts.success_rate)} />
        <Stat label="Total spend" value={fmt.usd(counts.total_cost_usd)} hint="estimated" />
      </div>

      {rec && (
        <Card title="Latest recommendation" className="highlight"
          actions={<Link className="btn ghost" to={`/runs/${rec.run_id}`}>Open run #{rec.run_id}</Link>}>
          <div className="rec">
            <div className="rec-name">{rec.recommended_agent}</div>
            <div className="muted small">
              Priorities: quality {fmt.pct(rec.weight_quality)} · cost {fmt.pct(rec.weight_cost)} ·
              latency {fmt.pct(rec.weight_latency)} · success {fmt.pct(rec.weight_success)} — requested by {rec.requested_by}
            </div>
            <p>{rec.explanation}</p>
          </div>
        </Card>
      )}

      <div className="grid-2">
        <Card title="Average quality (all completed runs)">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={leaderboard} layout="vertical" margin={{ left: 30, right: 20 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" domain={[0, 10]} />
              <YAxis type="category" dataKey="display_name" width={130} />
              <Tooltip formatter={(v) => Number(v).toFixed(2)} />
              <Bar dataKey="avg_quality" name="Quality /10" radius={[0, 4, 4, 0]}>
                {leaderboard.map((r) => <Cell key={r.version_id} fill={colorFor(r.version_id)} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
        <Card title="Cost vs latency">
          <DataTable
            columns={[{ key: 'display_name', label: 'Agent' }, { key: 'avg_cost_usd', label: 'Avg cost' },
              { key: 'avg_latency_ms', label: 'Avg latency' }, { key: 'success_rate', label: 'Success' }]}
            rows={leaderboard}
            render={{ avg_cost_usd: fmt.usd, avg_latency_ms: fmt.ms, success_rate: fmt.pct }}
          />
        </Card>
      </div>

      <Card title="Recent runs" actions={<Link className="btn ghost" to="/runs">All runs</Link>}>
        <DataTable
          columns={[{ key: 'run_id', label: '#' }, { key: 'benchmark_name', label: 'Benchmark' },
            { key: 'triggered_by', label: 'By' }, { key: 'status', label: 'Status' },
            { key: 'result_count', label: 'Results' }, { key: 'error_count', label: 'Errors' },
            { key: 'total_cost_usd', label: 'Cost' }, { key: 'started_at', label: 'Started' }]}
          rows={recent_runs}
          render={{
            run_id: (v) => <Link to={`/runs/${v}`}>#{v}</Link>,
            status: (v) => <Badge>{v}</Badge>, total_cost_usd: fmt.usd, started_at: fmt.date,
          }}
        />
      </Card>
    </>
  )
}
