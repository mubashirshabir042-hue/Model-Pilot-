import { Link } from 'react-router-dom'
import { fmt } from '../api.js'
import { Badge, Card, DataTable, Loading, useLoad } from '../components.jsx'

export default function Runs() {
  const { data, error } = useLoad('/runs')
  if (!data) return <Loading error={error} />
  return (
    <>
      <div className="page-head">
        <h1>Runs & Compare</h1>
        <p className="muted">Every execution of a benchmark. Open a completed run to compare agents with your own priorities.
          Failed runs were rolled back and kept only as an audit record.</p>
      </div>
      <Card>
        <DataTable
          columns={[{ key: 'run_id', label: '#' }, { key: 'benchmark_name', label: 'Benchmark' },
            { key: 'triggered_by', label: 'By' }, { key: 'status', label: 'Status' },
            { key: 'result_count', label: 'Results' }, { key: 'error_count', label: 'Errors' },
            { key: 'total_cost_usd', label: 'Cost' }, { key: 'duration_seconds', label: 'Duration' },
            { key: 'notes', label: 'Notes' }, { key: 'started_at', label: 'Started' }]}
          rows={data}
          render={{
            run_id: (v, r) => r.status === 'completed' ? <Link to={`/runs/${v}`}>#{v}</Link> : `#${v}`,
            status: (v) => <Badge>{v}</Badge>, total_cost_usd: fmt.usd,
            duration_seconds: (v) => (v == null ? '—' : `${v}s`), started_at: fmt.date,
          }}
          empty="No runs yet. Open a benchmark and press Run."
        />
      </Card>
    </>
  )
}
