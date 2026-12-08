"""Benchmark runs, per-result detail, human review and comparisons."""
from fastapi import APIRouter, HTTPException

from ..db import connection, fetch_all, fetch_one
from ..deps import not_found, require_role
from ..engine.recommender import PRESETS
from ..engine.runner import RunError, create_comparison, run_benchmark
from ..schemas import CompareIn, HumanScoreIn, RunIn

router = APIRouter(prefix="/api", tags=["runs"])


@router.get("/runs")
def list_runs(benchmark_id: int | None = None):
    if benchmark_id:
        return fetch_all("SELECT * FROM v_run_history WHERE benchmark_id = %s ORDER BY run_id DESC", (benchmark_id,))
    return fetch_all("SELECT * FROM v_run_history ORDER BY run_id DESC")


@router.post("/runs", status_code=201)
def start_run(body: RunIn):
    require_role(body.user_id)
    try:
        run_id = run_benchmark(body.benchmark_id, body.user_id, body.notes)
    except RunError as exc:
        raise HTTPException(400, f"Run failed and was rolled back: {exc}") from exc
    # give every new run a default (balanced) recommendation
    create_comparison(run_id, body.user_id, PRESETS["balanced"])
    return get_run(run_id)


@router.get("/runs/{run_id}")
def get_run(run_id: int):
    run = not_found(fetch_one("SELECT * FROM v_run_history WHERE run_id = %s", (run_id,)), "Run")
    run["metrics"] = fetch_all(
        "SELECT * FROM v_run_normalized_metrics WHERE run_id = %s ORDER BY avg_quality DESC", (run_id,))
    run["criteria"] = fetch_all(
        "SELECT * FROM v_criterion_breakdown WHERE run_id = %s ORDER BY display_name, weight DESC", (run_id,))
    run["comparisons"] = fetch_all(
        "SELECT * FROM v_comparison_summary WHERE run_id = %s ORDER BY created_at DESC", (run_id,))
    return run


@router.get("/runs/{run_id}/results")
def run_results(run_id: int):
    return fetch_all(
        """SELECT r.result_id, r.version_id, c.display_name, tc.case_number, tc.title AS test_case,
                  tc.difficulty, r.attempt_no, r.status, r.latency_ms, r.input_tokens, r.output_tokens,
                  r.estimated_cost_usd, r.error_message, r.output_text, q.quality_score,
                  (SELECT json_agg(json_build_object(
                          'criterion_id', ec.criterion_id, 'criterion', ec.name, 'score', qs.score,
                          'max', ec.max_score, 'scored_by', qs.scored_by, 'comment', qs.comment)
                          ORDER BY ec.weight DESC)
                     FROM quality_scores qs JOIN evaluation_criteria ec ON ec.criterion_id = qs.criterion_id
                    WHERE qs.result_id = r.result_id) AS scores
             FROM agent_run_results r
             JOIN v_agent_catalog c ON c.version_id = r.version_id
             JOIN test_cases tc     ON tc.test_case_id = r.test_case_id
             LEFT JOIN v_result_quality q ON q.result_id = r.result_id
            WHERE r.run_id = %s
            ORDER BY tc.case_number, c.display_name, r.attempt_no""", (run_id,))


@router.put("/results/{result_id}/scores")
def human_score(result_id: int, body: HumanScoreIn):
    """Human review: insert or overwrite one criterion score (UPSERT)."""
    require_role(body.scorer_user_id)
    with connection() as conn, conn.transaction():
        row = conn.execute(
            """INSERT INTO quality_scores (result_id, criterion_id, score, scored_by, scorer_user_id, comment)
               VALUES (%s,%s,%s,'human',%s,%s)
               ON CONFLICT (result_id, criterion_id) DO UPDATE
                  SET score = EXCLUDED.score, scored_by = 'human',
                      scorer_user_id = EXCLUDED.scorer_user_id, comment = EXCLUDED.comment,
                      scored_at = now()
               RETURNING *""",
            (result_id, body.criterion_id, body.score, body.scorer_user_id, body.comment)).fetchone()
    return row


@router.get("/presets")
def presets():
    return PRESETS


@router.post("/runs/{run_id}/compare", status_code=201)
def compare(run_id: int, body: CompareIn):
    require_role(body.user_id)
    try:
        return create_comparison(run_id, body.user_id, body.weights.model_dump())
    except RunError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/runs/{run_id}/preview")
def preview(run_id: int, body: CompareIn):
    """What-if ranking for the sliders: same maths, nothing is stored."""
    from ..engine.recommender import explain, normalize_weights, rank_agents

    rows = fetch_all("SELECT * FROM v_run_normalized_metrics WHERE run_id = %s", (run_id,))
    try:
        ranking = rank_agents(rows, body.weights.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    w = normalize_weights(body.weights.model_dump())
    return {"weights": w, "explanation": explain(ranking, w), "rankings": [r.__dict__ for r in ranking]}


@router.get("/comparisons/{comparison_id}")
def get_comparison(comparison_id: int):
    cm = not_found(fetch_one("SELECT * FROM v_comparison_summary WHERE comparison_id = %s", (comparison_id,)),
                   "Comparison")
    cm["rankings"] = fetch_all(
        """SELECT cr.*, c.display_name FROM comparison_rankings cr
             JOIN v_agent_catalog c ON c.version_id = cr.version_id
            WHERE cr.comparison_id = %s ORDER BY cr.rank_position""", (comparison_id,))
    return cm
