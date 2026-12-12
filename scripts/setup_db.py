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
    from app.engine.adapters import groq_available, llm_available
    from app.engine.recommender import PRESETS
    from app.engine.runner import create_comparison, run_benchmark

    pool.open()
    with pool.connection() as conn:
        benches = conn.execute("""SELECT b.benchmark_id, b.name FROM modelpilot.benchmarks b
                                   WHERE b.status = 'active' ORDER BY b.benchmark_id""").fetchall()
        users = {r["email"]: r["user_id"] for r in conn.execute("SELECT email, user_id FROM modelpilot.users")}
        # Live agents whose API key is set: Claude models, and Groq for every other llm model
        # (same rule as adapters.llm_provider)
        providers = [p for p, ok in (("anthropic", llm_available()), ("groq", groq_available())) if ok]
        for provider in providers:
            groq = provider == "groq"
            is_groq = ("COALESCE(av.config->>'provider', "
                       "CASE WHEN av.model_name ILIKE 'claude%' THEN 'anthropic' ELSE 'groq' END) = 'groq'")
            match = is_groq if groq else f"NOT ({is_groq})"
            conn.execute(f"""UPDATE modelpilot.agent_versions av SET is_active = TRUE
                              WHERE av.adapter_type = 'llm' AND {match}""")
            # each live agent joins the active benchmarks of its own task
            conn.execute(f"""INSERT INTO modelpilot.benchmark_participants (benchmark_id, version_id)
                             SELECT b.benchmark_id, av.version_id
                               FROM modelpilot.agent_versions av
                               JOIN modelpilot.agents a ON a.agent_id = av.agent_id
                               JOIN modelpilot.benchmarks b ON b.task_id = a.task_id AND b.status = 'active'
                              WHERE av.adapter_type = 'llm' AND {match}
                             ON CONFLICT DO NOTHING""")
            print(f"  {'GROQ_API_KEY' if groq else 'ANTHROPIC_API_KEY'} found: "
                  f"{'Groq Mailer joins' if groq else 'the LiveLLM agents join'} their benchmarks (real API calls)")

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
