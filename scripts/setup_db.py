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

SQL_FILES = ["01_schema.sql", "02_triggers.sql", "03_views.sql", "04_procedures.sql", "05_seed.sql"]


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
        bench = conn.execute("SELECT benchmark_id FROM modelpilot.benchmarks WHERE status = 'active' "
                             "ORDER BY benchmark_id LIMIT 1").fetchone()["benchmark_id"]
        users = {r["email"]: r["user_id"] for r in conn.execute("SELECT email, user_id FROM modelpilot.users")}
        if llm_available():
            conn.execute("""UPDATE modelpilot.agent_versions SET is_active = TRUE
                             WHERE model_name IS NOT NULL AND adapter_type = 'llm'""")
            conn.execute("""INSERT INTO modelpilot.benchmark_participants (benchmark_id, version_id)
                            SELECT %s, version_id FROM modelpilot.agent_versions WHERE adapter_type = 'llm'
                            ON CONFLICT DO NOTHING""", (bench,))
            print("  ANTHROPIC_API_KEY found: LiveLLM Mailer joins the benchmark (real API calls)")

    plan = [
        ("saad@modelpilot.local", "Baseline run", "balanced"),
        ("mubashir@modelpilot.local", "Repeat run to check consistency", "quality_first"),
        ("joun@modelpilot.local", "Pre-demo run", "budget"),
    ]
    for email, note, preset in plan:
        run_id = run_benchmark(bench, users[email], note)
        create_comparison(run_id, users[email], PRESETS["balanced"])
        if preset != "balanced":
            create_comparison(run_id, users[email], PRESETS[preset])
        print(f"  run {run_id} completed ({note}); comparisons: balanced{'' if preset == 'balanced' else ', ' + preset}")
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
