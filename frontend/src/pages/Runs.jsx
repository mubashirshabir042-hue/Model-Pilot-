import { Link } from 'react-router-dom'
import { fmt } from '../api.js'
import { Badge, Card, DataTable, Loading, Tip, useLoad } from '../components.jsx'

export default function Runs() {
  const { data, error } = useLoad('/runs')
  if (!data) return <Loading error={error} />
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Results</h1>
          <p className="muted">Every time a test was run. Click a run number to see which agent won and why.</p>
        </div>
      </div>
      <Tip>Click the <b>#number</b> of a completed run to compare the agents. Runs that failed were rolled back
        (nothing half-saved) and are kept only as a record.</Tip>
      <Card>
        <DataTable
          columns={[{ key: 'run_id', label: 'Run' }, { key: 'benchmark_name', label: 'Test (benchmark)' },
            { key: 'triggered_by', label: 'Run by' }, { key: 'status', label: 'Status' },
            { key: 'result_count', label: 'Answers' }, { key: 'error_count', label: 'Problems' },
            { key: 'total_cost_usd', label: 'Cost' }, { key: 'duration_seconds', label: 'Took' },
            { key: 'notes', label: 'Notes' }, { key: 'started_at', label: 'When' }]}
          rows={data}
          render={{
            run_id: (v, r) => r.status === 'completed' ? <Link to={`/runs/${v}`}>#{v}</Link> : `#${v}`,
            status: (v) => <Badge>{v}</Badge>, total_cost_usd: fmt.usd,
            duration_seconds: (v) => (v == null ? '—' : `${v}s`), started_at: fmt.date,
          }}
          empty="Nothing has been run yet. Open a benchmark and press Run."
        />
      </Card>
    </>
  )
}
