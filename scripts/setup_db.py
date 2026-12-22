"""Build the ModelPilot database from scratch and generate demo runs.

    cd backend
    python ../scripts/setup_db.py            # schema + seed + 3 demo runs
    python ../scripts/setup_db.py --no-runs  # schema + seed only

WARNING: drops and recreates the `modelpilot` schema (all data is reset).
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import psycopg  # noqa: E402

from app.config import settings  # noqa: E402

SQL_FILES = ["01_schema.sql", "02_triggers.sql", "03_views.sql", "04_procedures.sql", "05_seed.sql",
             "08_more_benchmarks.sql", "09_cold_email_rules.sql"]


def build_schema():
    with psycopg.connect(settings.database_url, autocommit=False) as conn:
        for name in SQL_FILES:
            print(f"  running {name}")
            conn.execute((ROOT / "database" / name).read_text(encoding="utf-8"))
        conn.commit()


def demo_runs():
    from app.db import pool
    from app.engine.adapters import llm_available
    from app.engine.recommender import PRESETS
    from app.engine.runner import create_comparison, run_benchmark

    pool.open()
    with pool.connection() as conn:
        benches = conn.execute("""SELECT b.benchmark_id, b.name FROM modelpilot.benchmarks b
                                   WHERE b.status = 'active' ORDER BY b.benchmark_id""").fetchall()
        users = {r["email"]: r["user_id"] for r in conn.execute("SELECT email, user_id FROM modelpilot.users")}
        if llm_available():
            conn.execute("""UPDATE modelpilot.agent_versions SET is_active = TRUE
                             WHERE model_name IS NOT NULL AND adapter_type = 'llm'""")
            # each live LLM agent joins the active benchmarks of its own task
            conn.execute("""INSERT INTO modelpilot.benchmark_participants (benchmark_id, version_id)
                            SELECT b.benchmark_id, c.version_id
                              FROM modelpilot.v_agent_catalog c
                              JOIN modelpilot.benchmarks b ON b.task_id = c.task_id AND b.status = 'active'
                             WHERE c.adapter_type = 'llm'
                            ON CONFLICT DO NOTHING""")
            print("  ANTHROPIC_API_KEY found: the LiveLLM agents join their benchmarks (real API calls)")

    # the first (cold-email) benchmark gets three runs to show history; the others one each
    first = benches[0]["benchmark_id"]
    plan = [
        (first, "saad@modelpilot.local", "Baseline run", "balanced"),
        (first, "mubashir@modelpilot.local", "Repeat run to check consistency", "quality_first"),
        (first, "joun@modelpilot.local", "Pre-demo run", "budget"),
    ]
    authors = ["mubashir@modelpilot.local", "joun@modelpilot.local", "saad@modelpilot.local"]
    for i, b in enumerate(benches[1:]):
        plan.append((b["benchmark_id"], authors[i % len(authors)], "Baseline run", "quality_first"))
        plan.append((b["benchmark_id"], authors[(i + 1) % len(authors)], "Repeat run", "budget"))

    for bench, email, note, preset in plan:
        run_id = run_benchmark(bench, users[email], note)
        create_comparison(run_id, users[email], PRESETS["balanced"])
        if preset != "balanced":
            create_comparison(run_id, users[email], PRESETS[preset])
        print(f"  run {run_id} completed (benchmark {bench}, {note}); "
              f"comparisons: balanced{'' if preset == 'balanced' else ', ' + preset}")
    pool.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-runs", action="store_true")
    args = ap.parse_args()
    print("Building schema ...")
    build_schema()
    if not args.no_runs:
        print("Generating demo benchmark runs ...")
        demo_runs()
    print("Done.")
