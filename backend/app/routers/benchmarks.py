"""Benchmarks, their test cases, evaluation criteria and participants."""
from fastapi import APIRouter
from psycopg.types.json import Jsonb

from ..db import execute_returning, fetch_all, fetch_one
from ..deps import not_found, require_role
from ..engine.task_kits import kit_for
from ..schemas import BenchmarkIn, BenchmarkStatusIn, CriterionIn, ParticipantIn, TestCaseIn

router = APIRouter(prefix="/api/benchmarks", tags=["benchmarks"])


@router.get("")
def list_benchmarks():
    return fetch_all("SELECT * FROM v_benchmark_overview ORDER BY benchmark_id")


@router.get("/{benchmark_id}")
def get_benchmark(benchmark_id: int):
    b = not_found(fetch_one("SELECT * FROM v_benchmark_overview WHERE benchmark_id = %s", (benchmark_id,)),
                  "Benchmark")
    kit = kit_for(b["task_name"])
    b["kit"], b["auto_criteria"], b["input_template"] = kit.key, kit.auto_criteria, kit.input_template
    b["test_cases"] = fetch_all(
        "SELECT * FROM test_cases WHERE benchmark_id = %s ORDER BY case_number", (benchmark_id,))
    b["criteria"] = fetch_all(
        "SELECT * FROM evaluation_criteria WHERE benchmark_id = %s ORDER BY weight DESC, name", (benchmark_id,))
    b["participants"] = fetch_all(
        """SELECT c.*, bp.added_at FROM benchmark_participants bp
             JOIN v_agent_catalog c ON c.version_id = bp.version_id
            WHERE bp.benchmark_id = %s ORDER BY c.display_name""", (benchmark_id,))
    # versions of the same task (or general-purpose ones) that could still join
    b["eligible_versions"] = fetch_all(
        """SELECT c.version_id, c.display_name, c.adapter_type, c.is_active
             FROM v_agent_catalog c
             JOIN benchmarks bm ON (bm.task_id = c.task_id OR c.task_id IS NULL) AND bm.benchmark_id = %s
            WHERE c.version_id NOT IN (SELECT version_id FROM benchmark_participants WHERE benchmark_id = %s)
            ORDER BY c.display_name""", (benchmark_id, benchmark_id))
    b["runs"] = fetch_all("SELECT * FROM v_run_history WHERE benchmark_id = %s ORDER BY run_id DESC",
                          (benchmark_id,))
    return b


@router.post("", status_code=201)
def create_benchmark(body: BenchmarkIn, user_id: int):
    require_role(user_id)
    return execute_returning(
        """INSERT INTO benchmarks (project_id, task_id, name, goal, repetitions, timeout_seconds)
           VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
        (body.project_id, body.task_id, body.name, body.goal, body.repetitions, body.timeout_seconds))


@router.patch("/{benchmark_id}/status")
def set_status(benchmark_id: int, body: BenchmarkStatusIn, user_id: int):
    require_role(user_id)
    return not_found(execute_returning(
        "UPDATE benchmarks SET status = %s WHERE benchmark_id = %s RETURNING benchmark_id, status",
        (body.status, benchmark_id)), "Benchmark")


@router.post("/{benchmark_id}/test-cases", status_code=201)
def add_test_case(benchmark_id: int, body: TestCaseIn, user_id: int):
    require_role(user_id)
    # next case number computed with a subquery inside the INSERT
    return execute_returning(
        """INSERT INTO test_cases (benchmark_id, case_number, title, input_payload, expected_notes, difficulty)
           VALUES (%s, (SELECT COALESCE(MAX(case_number), 0) + 1 FROM test_cases WHERE benchmark_id = %s),
                   %s, %s, %s, %s) RETURNING *""",
        (benchmark_id, benchmark_id, body.title, Jsonb(body.input_payload), body.expected_notes, body.difficulty))


@router.delete("/{benchmark_id}/test-cases/{test_case_id}", status_code=204)
def delete_test_case(benchmark_id: int, test_case_id: int, user_id: int):
    require_role(user_id)
    not_found(execute_returning(
        "DELETE FROM test_cases WHERE benchmark_id = %s AND test_case_id = %s RETURNING test_case_id",
        (benchmark_id, test_case_id)), "Test case")


@router.post("/{benchmark_id}/criteria", status_code=201)
def add_criterion(benchmark_id: int, body: CriterionIn, user_id: int):
    require_role(user_id)
    return execute_returning(
        """INSERT INTO evaluation_criteria (benchmark_id, name, description, weight, min_score, max_score, scoring_method)
           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (benchmark_id, body.name, body.description, body.weight, body.min_score, body.max_score,
         body.scoring_method))


@router.delete("/{benchmark_id}/criteria/{criterion_id}", status_code=204)
def delete_criterion(benchmark_id: int, criterion_id: int, user_id: int):
    require_role(user_id)
    not_found(execute_returning(
        "DELETE FROM evaluation_criteria WHERE benchmark_id = %s AND criterion_id = %s RETURNING criterion_id",
        (benchmark_id, criterion_id)), "Criterion")


@router.post("/{benchmark_id}/participants", status_code=201)
def add_participant(benchmark_id: int, body: ParticipantIn, user_id: int):
    require_role(user_id)
    return execute_returning(
        "INSERT INTO benchmark_participants (benchmark_id, version_id) VALUES (%s,%s) RETURNING *",
        (benchmark_id, body.version_id))


@router.delete("/{benchmark_id}/participants/{version_id}", status_code=204)
def remove_participant(benchmark_id: int, version_id: int, user_id: int):
    require_role(user_id)
    not_found(execute_returning(
        "DELETE FROM benchmark_participants WHERE benchmark_id = %s AND version_id = %s RETURNING version_id",
        (benchmark_id, version_id)), "Participant")
