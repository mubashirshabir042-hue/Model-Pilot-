"""Benchmark execution and comparison — the two multi-statement transactions.

run_benchmark():   fn_start_run -> sp_record_result (per agent x case x attempt)
                   -> sp_finish_run, all inside ONE transaction. Either the whole
                   run with every result and score is stored, or nothing is.
create_comparison(): comparisons row + one comparison_rankings row per agent,
                   in ONE transaction.
"""
from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from ..db import connection
from .adapters import get_adapter
from .recommender import explain, normalize_weights, rank_agents
from .task_kits import kit_for


class RunError(Exception):
    pass


def run_benchmark(benchmark_id: int, user_id: int, notes: str | None = None) -> int:
    try:
        with connection() as conn, conn.transaction():
            run_id = conn.execute("SELECT fn_start_run(%s, %s, %s) AS run_id",
                                  (benchmark_id, user_id, notes)).fetchone()["run_id"]

            bench = conn.execute(
                """SELECT b.repetitions, b.timeout_seconds, t.name AS task_name, t.description AS task_description
                     FROM benchmarks b JOIN tasks t ON t.task_id = b.task_id
                    WHERE b.benchmark_id = %s""", (benchmark_id,)).fetchone()
            kit = kit_for(bench["task_name"], bench["task_description"])
            versions = conn.execute(
                """SELECT av.version_id, av.adapter_type, av.endpoint_url, av.model_name, av.config
                     FROM benchmark_participants bp
                     JOIN agent_versions av ON av.version_id = bp.version_id
                    WHERE bp.benchmark_id = %s AND av.is_active ORDER BY av.version_id""", (benchmark_id,)).fetchall()
            cases = conn.execute(
                """SELECT test_case_id, case_number, input_payload, difficulty
                     FROM test_cases WHERE benchmark_id = %s ORDER BY case_number""",
                (benchmark_id,)).fetchall()
            criteria = conn.execute(
                """SELECT criterion_id, name, min_score, max_score, scoring_method
                     FROM evaluation_criteria WHERE benchmark_id = %s""", (benchmark_id,)).fetchall()

            for v in versions:
                adapter = get_adapter(v, bench["timeout_seconds"], kit)
                for case in cases:
                    for attempt in range(1, bench["repetitions"] + 1):
                        meta = {"test_case_id": case["test_case_id"], "case_number": case["case_number"],
                                "difficulty": case["difficulty"], "attempt": attempt, "run_seed": run_id}
                        out = adapter.generate(case["input_payload"], meta)
                        scores = (kit.score(out.text, case["input_payload"], criteria)
                                  if out.status == "success" and out.text else None)
                        conn.execute(
                            "CALL sp_record_result(%s,%s,%s,%s::smallint,%s,%s,%s,%s,%s,%s,%s,NULL)",
                            (run_id, v["version_id"], case["test_case_id"], attempt, out.status,
                             out.text, out.latency_ms, out.input_tokens, out.output_tokens, out.error,
                             Jsonb({str(k): s for k, s in scores.items()}) if scores else None))

            conn.execute("CALL sp_finish_run(%s, 'completed')", (run_id,))
            return run_id
    except Exception as exc:
        # The transaction above rolled back. Keep an audit trail of the failed attempt.
        message = str(exc).split("\n")[0][:500]
        try:
            with connection() as conn:
                conn.execute(
                    """INSERT INTO benchmark_runs (benchmark_id, triggered_by, status, finished_at, notes)
                       SELECT %s, %s, 'failed', now(), %s
                        WHERE EXISTS (SELECT 1 FROM benchmarks WHERE benchmark_id = %s)""",
                    (benchmark_id, user_id, f"Rolled back: {message}", benchmark_id))
        except Exception:
            pass
        raise RunError(message) from exc


def create_comparison(run_id: int, user_id: int, weights: dict[str, float]) -> dict[str, Any]:
    w = normalize_weights(weights)
    with connection() as conn, conn.transaction():
        status = conn.execute("SELECT status FROM benchmark_runs WHERE run_id = %s", (run_id,)).fetchone()
        if not status:
            raise RunError(f"Run {run_id} does not exist")
        if status["status"] != "completed":
            raise RunError(f"Run {run_id} is {status['status']}; only completed runs can be compared")

        rows = conn.execute("SELECT * FROM v_run_normalized_metrics WHERE run_id = %s", (run_id,)).fetchall()
        try:
            ranking = rank_agents(rows, w)
        except ValueError as exc:
            raise RunError(str(exc)) from exc
        explanation = explain(ranking, w)

        comparison_id = conn.execute(
            """INSERT INTO comparisons (run_id, requested_by, weight_quality, weight_cost, weight_latency,
                                        weight_success, recommended_version_id, explanation)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING comparison_id""",
            (run_id, user_id, w["quality"], w["cost"], w["latency"], w["success"],
             ranking[0].version_id, explanation)).fetchone()["comparison_id"]

        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO comparison_rankings (comparison_id, version_id, rank_position, weighted_score,
                                                   avg_quality, avg_cost_usd, avg_latency_ms, success_rate)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                [(comparison_id, r.version_id, r.rank, r.weighted_score, r.avg_quality, r.avg_cost_usd,
                  r.avg_latency_ms, r.success_rate) for r in ranking])

    return {
        "comparison_id": comparison_id,
        "run_id": run_id,
        "weights": w,
        "recommended_version_id": ranking[0].version_id,
        "recommended_agent": ranking[0].display_name,
        "explanation": explanation,
        "rankings": [r.__dict__ for r in ranking],
    }

