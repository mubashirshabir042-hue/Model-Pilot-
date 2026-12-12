"""Users, tasks, projects, agents and agent versions."""
from fastapi import APIRouter
from psycopg.types.json import Jsonb

from ..db import connection, execute_returning, fetch_all, fetch_one
from ..deps import not_found, require_role
from ..engine.adapters import llm_available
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
    return {"llm_available": llm_available(), "agents": rows}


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
    latest = fetch_one("SELECT * FROM v_comparison_summary ORDER BY created_at DESC LIMIT 1")
    leaderboard = fetch_all("SELECT * FROM v_agent_overall_performance ORDER BY avg_quality DESC")
    recent_runs = fetch_all("SELECT * FROM v_run_history ORDER BY run_id DESC LIMIT 5")
    return {"counts": counts, "latest_recommendation": latest,
            "leaderboard": leaderboard, "recent_runs": recent_runs}
