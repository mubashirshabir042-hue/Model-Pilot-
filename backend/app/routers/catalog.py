"""Users, tasks, projects, agents and agent versions."""
from fastapi import APIRouter
from psycopg.types.json import Jsonb

from ..db import connection, execute_returning, fetch_all, fetch_one
from ..deps import not_found, require_role
from ..engine.adapters import groq_available, llm_available
from ..engine.task_kits import kit_for
from ..schemas import AgentWithVersionIn, ProjectIn, TaskIn, VersionIn, VersionPatch

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/users")
def list_users():
    return fetch_all("SELECT user_id, full_name, email, role, created_at FROM users ORDER BY user_id")


def with_kit(task: dict) -> dict:
    """Add what the engine knows about this task: dedicated or generic kit, auto-scored criteria."""
    kit = kit_for(task["name"], task.get("description"))
    return {**task, "kit": kit.key, "auto_criteria": kit.auto_criteria, "input_template": kit.input_template}


@router.get("/tasks")
def list_tasks():
    return [with_kit(t) for t in fetch_all(
        """SELECT t.*, COUNT(a.agent_id) AS agent_count
             FROM tasks t LEFT JOIN agents a ON a.task_id = t.task_id
            GROUP BY t.task_id ORDER BY t.task_id""")]


@router.post("/tasks", status_code=201)
def create_task(body: TaskIn, user_id: int):
    """A new task category. Without a dedicated kit it is benchmarked with the generic kit."""
    require_role(user_id)
    return with_kit(execute_returning(
        "INSERT INTO tasks (name, description, output_type) VALUES (%s,%s,%s) RETURNING *",
        (body.name, body.description, body.output_type)))


@router.get("/projects")
def list_projects():
    return fetch_all(
        """SELECT p.project_id, p.name, p.description, p.created_at, u.full_name AS owner,
                  COUNT(b.benchmark_id) AS benchmark_count
             FROM projects p
             JOIN users u ON u.user_id = p.owner_id
             LEFT JOIN benchmarks b ON b.project_id = p.project_id
            GROUP BY p.project_id, u.full_name ORDER BY p.project_id""")


@router.post("/projects", status_code=201)
def create_project(body: ProjectIn):
    require_role(body.owner_id)
    return execute_returning(
        "INSERT INTO projects (owner_id, name, description) VALUES (%s,%s,%s) RETURNING *",
        (body.owner_id, body.name, body.description))


@router.get("/agents")
def list_agents():
    rows = fetch_all(
        """SELECT c.*, a.description,
                  (SELECT COUNT(*) FROM benchmark_participants bp WHERE bp.version_id = c.version_id) AS benchmark_count,
                  p.avg_quality, p.avg_cost_usd, p.avg_latency_ms, p.success_rate, p.runs
             FROM v_agent_catalog c
             JOIN agents a ON a.agent_id = c.agent_id
             LEFT JOIN v_agent_overall_performance p ON p.version_id = c.version_id
            ORDER BY c.agent_name, c.version_label""")
    return {"llm_available": llm_available(), "groq_available": groq_available(), "agents": rows}


@router.post("/agents", status_code=201)
def create_agent(body: AgentWithVersionIn):
    require_role(body.created_by)
    v = body.version
    with connection() as conn, conn.transaction():
        agent = conn.execute(
            """INSERT INTO agents (task_id, created_by, name, provider, description)
               VALUES (%s,%s,%s,%s,%s) RETURNING agent_id""",
            (body.task_id, body.created_by, body.name, body.provider, body.description)).fetchone()
        version = conn.execute(
            """INSERT INTO agent_versions (agent_id, version_label, adapter_type, endpoint_url, model_name,
                   config, cost_per_1k_input_tokens, cost_per_1k_output_tokens, is_active)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING version_id""",
            (agent["agent_id"], v.version_label, v.adapter_type, str(v.endpoint_url) if v.endpoint_url else None,
             v.model_name, Jsonb(v.config), v.cost_per_1k_input_tokens, v.cost_per_1k_output_tokens,
             v.is_active)).fetchone()
    return {"agent_id": agent["agent_id"], "version_id": version["version_id"]}


@router.post("/agents/{agent_id}/versions", status_code=201)
def add_version(agent_id: int, body: VersionIn, user_id: int):
    require_role(user_id)
    not_found(fetch_one("SELECT 1 FROM agents WHERE agent_id = %s", (agent_id,)), "Agent")
    return execute_returning(
        """INSERT INTO agent_versions (agent_id, version_label, adapter_type, endpoint_url, model_name,
               config, cost_per_1k_input_tokens, cost_per_1k_output_tokens, is_active)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING version_id""",
        (agent_id, body.version_label, body.adapter_type, str(body.endpoint_url) if body.endpoint_url else None,
         body.model_name, Jsonb(body.config), body.cost_per_1k_input_tokens, body.cost_per_1k_output_tokens,
         body.is_active))


@router.patch("/versions/{version_id}")
def set_version_active(version_id: int, body: VersionPatch, user_id: int):
    require_role(user_id)
    return not_found(execute_returning(
        "UPDATE agent_versions SET is_active = %s WHERE version_id = %s RETURNING version_id, is_active",
        (body.is_active, version_id)), "Agent version")


@router.get("/stats")
def dashboard_stats():
    counts = fetch_one(
        """SELECT (SELECT COUNT(*) FROM agents)                                  AS agents,
                  (SELECT COUNT(*) FROM agent_versions WHERE is_active)          AS active_versions,
                  (SELECT COUNT(*) FROM benchmarks WHERE status = 'active')      AS active_benchmarks,
                  (SELECT COUNT(*) FROM benchmark_runs WHERE status='completed') AS completed_runs,
                  (SELECT COUNT(*) FROM agent_run_results)                       AS results,
                  (SELECT COALESCE(SUM(estimated_cost_usd),0) FROM agent_run_results) AS total_cost_usd,
                  (SELECT ROUND(AVG(CASE WHEN status='success' THEN 1.0 ELSE 0 END),4)
                     FROM agent_run_results)                                     AS success_rate""")
    counts["running_runs"] = fetch_one(
        "SELECT COUNT(*) AS n FROM benchmark_runs WHERE status = 'running'")["n"]
    latest = fetch_one("SELECT * FROM v_comparison_summary ORDER BY created_at DESC LIMIT 1")
    leaderboard = fetch_all("SELECT * FROM v_agent_overall_performance ORDER BY avg_quality DESC")
    recent_runs = fetch_all("SELECT * FROM v_run_history ORDER BY run_id DESC LIMIT 5")
    return {"counts": counts, "latest_recommendation": latest,
            "leaderboard": leaderboard, "recent_runs": recent_runs,
            "run_trend": run_trend(), "setup": setup_steps(), "activity": recent_activity(),
            "alerts": alerts(), "recommendations": latest_per_benchmark()}


def latest_per_benchmark() -> list[dict]:
    """The newest saved recommendation of every benchmark (DISTINCT ON)."""
    return fetch_all(
        """SELECT DISTINCT ON (cs.benchmark_id) cs.*, b.name AS benchmark_name, t.name AS task_name
             FROM v_comparison_summary cs
             JOIN benchmarks b ON b.benchmark_id = cs.benchmark_id
             JOIN tasks      t ON t.task_id      = b.task_id
            ORDER BY cs.benchmark_id, cs.created_at DESC""")


def run_trend() -> list[dict]:
    """One row per completed run: outcome counts and headline metrics (drives charts and KPIs)."""
    return fetch_all(
        """SELECT br.run_id, br.started_at, b.benchmark_id, b.name AS benchmark_name, t.name AS task_name,
                  COUNT(r.result_id)                                   AS results,
                  COUNT(*) FILTER (WHERE r.status = 'success')         AS success,
                  COUNT(*) FILTER (WHERE r.status = 'failed')          AS failed,
                  COUNT(*) FILTER (WHERE r.status = 'timeout')         AS timeout,
                  COUNT(*) FILTER (WHERE r.status = 'error')           AS error,
                  ROUND(AVG(COALESCE(q.quality_score, 0)), 2)          AS avg_quality,
                  ROUND(AVG(r.estimated_cost_usd), 6)                  AS avg_cost_usd,
                  ROUND(SUM(r.estimated_cost_usd), 6)                  AS total_cost_usd,
                  ROUND(AVG(r.latency_ms), 1)                          AS avg_latency_ms,
                  ROUND(AVG(CASE WHEN r.status = 'success' THEN 1.0 ELSE 0 END), 4) AS success_rate
             FROM benchmark_runs br
             JOIN benchmarks b ON b.benchmark_id = br.benchmark_id
             JOIN tasks      t ON t.task_id      = b.task_id
             JOIN agent_run_results r ON r.run_id = br.run_id
             LEFT JOIN v_result_quality q ON q.result_id = r.result_id
            WHERE br.status = 'completed'
            GROUP BY br.run_id, b.benchmark_id, b.name, t.name
            ORDER BY br.run_id""")


def setup_steps() -> list[dict]:
    """Getting-started checklist, each step checked with an EXISTS query."""
    row = fetch_one(
        """SELECT EXISTS (SELECT 1 FROM v_agent_catalog WHERE is_active
                           GROUP BY task_id HAVING COUNT(*) >= 2)                        AS agents,
                  EXISTS (SELECT 1 FROM benchmarks b
                           WHERE EXISTS (SELECT 1 FROM test_cases tc
                                          WHERE tc.benchmark_id = b.benchmark_id))       AS cases,
                  EXISTS (SELECT 1 FROM evaluation_criteria GROUP BY benchmark_id
                          HAVING ABS(SUM(weight) - 1) < 0.01)                            AS criteria,
                  EXISTS (SELECT 1 FROM benchmark_runs WHERE status = 'completed')       AS run,
                  EXISTS (SELECT 1 FROM comparisons)                                     AS comparison,
                  EXISTS (SELECT 1 FROM quality_scores WHERE scored_by = 'human')        AS review""")
    steps = [
        ("agents", "Register competing agents", "At least two active versions for one task", "/agents"),
        ("cases", "Add test cases", "The same inputs every agent receives", "/benchmarks"),
        ("criteria", "Weight the criteria", "Criterion weights of a benchmark add up to 100%", "/benchmarks"),
        ("run", "Run a benchmark", "Every agent x every case, in one transaction", "/benchmarks"),
        ("comparison", "Save a recommendation", "Pick your priorities on a run page", "/runs"),
        ("review", "Review a score by hand", "Override an automatic score as a human", "/runs"),
    ]
    return [{"key": k, "title": t, "hint": h, "link": link, "done": row[k]} for k, t, h, link in steps]


def recent_activity(limit: int = 8) -> list[dict]:
    """Latest events across four tables (UNION ALL)."""
    return fetch_all(
        """SELECT * FROM (
             SELECT 'run' AS kind, br.started_at AS at, u.full_name AS actor,
                    'Ran ' || b.name AS text, '/runs/' || br.run_id AS link, br.status AS detail
               FROM benchmark_runs br
               JOIN benchmarks b ON b.benchmark_id = br.benchmark_id
               JOIN users u ON u.user_id = br.triggered_by
             UNION ALL
             SELECT 'comparison', cs.created_at, cs.requested_by,
                    'Recommended ' || cs.recommended_agent, '/runs/' || cs.run_id,
                    'score ' || ROUND(cs.winner_score, 3)
               FROM v_comparison_summary cs
             UNION ALL
             SELECT 'review', qs.scored_at, u.full_name,
                    'Reviewed a ' || ec.name || ' score', '/runs/' || r.run_id, qs.score::text || ' / ' || ec.max_score
               FROM quality_scores qs
               JOIN evaluation_criteria ec ON ec.criterion_id = qs.criterion_id
               JOIN agent_run_results r ON r.result_id = qs.result_id
               JOIN users u ON u.user_id = qs.scorer_user_id
              WHERE qs.scored_by = 'human'
             UNION ALL
             SELECT 'agent', a.created_at, u.full_name, 'Registered agent ' || a.name, '/agents', t.name
               FROM agents a
               JOIN users u ON u.user_id = a.created_by
               JOIN tasks t ON t.task_id = a.task_id
           ) events
           ORDER BY at DESC
           LIMIT %s""", (limit,))


def alerts() -> list[dict]:
    """Things that need attention: rolled-back runs and benchmarks that cannot run yet."""
    failed = fetch_all(
        """SELECT 'failed_run' AS kind, 'Run #' || run_id || ' was rolled back' AS text,
                  COALESCE(notes, benchmark_name) AS detail, '/benchmarks/' || benchmark_id AS link,
                  started_at AS at
             FROM v_run_history WHERE status = 'failed' ORDER BY run_id DESC LIMIT 5""")
    not_ready = fetch_all(
        """SELECT 'benchmark' AS kind, name || ' is not ready to run' AS text,
                  CONCAT_WS(', ',
                    CASE WHEN COALESCE(ABS(criteria_weight_total - 1), 1) >= 0.01
                         THEN 'criteria weights total ' || COALESCE(criteria_weight_total, 0) END,
                    CASE WHEN participant_count < 2 THEN participant_count || ' agent(s)' END,
                    CASE WHEN test_case_count = 0 THEN 'no test cases' END) AS detail,
                  '/benchmarks/' || benchmark_id AS link, last_run_at AS at
             FROM v_benchmark_overview
            WHERE status <> 'archived'
              AND (COALESCE(ABS(criteria_weight_total - 1), 1) >= 0.01
                   OR participant_count < 2 OR test_case_count = 0)""")
    return failed + not_ready


@router.get("/search")
def search(q: str):
    """Global search over agents, benchmarks, tasks and runs (ILIKE, UNION ALL)."""
    q = q.strip()
    if len(q) < 2:
        return []
    like = f"%{q.replace('%', '').replace('_', '')}%"
    return fetch_all(
        """SELECT * FROM (
             SELECT 'agent' AS kind, display_name AS label, task_name || ' · ' || provider AS sub,
                    '/agents' AS link
               FROM v_agent_catalog WHERE display_name ILIKE %(q)s OR provider ILIKE %(q)s
             UNION ALL
             SELECT 'benchmark', name, task_name || ' · ' || status, '/benchmarks/' || benchmark_id
               FROM v_benchmark_overview WHERE name ILIKE %(q)s OR goal ILIKE %(q)s OR task_name ILIKE %(q)s
             UNION ALL
             SELECT 'run', 'Run #' || run_id, benchmark_name || ' · ' || triggered_by, '/runs/' || run_id
               FROM v_run_history
              WHERE status = 'completed'
                AND ('#' || run_id ILIKE %(q)s OR benchmark_name ILIKE %(q)s OR notes ILIKE %(q)s
                     OR triggered_by ILIKE %(q)s)
             UNION ALL
             SELECT 'task', name, COALESCE(description, ''), '/benchmarks'
               FROM tasks WHERE name ILIKE %(q)s
           ) hits
           LIMIT 12""", {"q": like})
