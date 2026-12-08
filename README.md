# ModelPilot — AI Agent Benchmarking and Comparison System

CSC204 Database Systems semester project · Saad Sajjad (25SP-033-AI), Mubashir (25SP-031-AI), Joun (25SP-030-AI)

ModelPilot gives several AI agents the **same task and the same inputs**. It records quality, cost, latency
and errors in PostgreSQL, then recommends an agent **for the user's chosen priorities** and explains the
trade-offs. The first version benchmarks cold-email agents.

| Layer | Tech | Where |
|---|---|---|
| Database | PostgreSQL 15+ (14 tables, 9 views, 6 triggers, functions/procedures) | `database/` |
| Evaluation engine | Python: agent adapters, rule-based scorer, weighted recommender | `backend/app/engine/` |
| API | FastAPI + psycopg 3 (raw SQL) | `backend/app/` |
| Dashboard | React + Vite + Recharts | `frontend/` |
| Docs | ER diagram, normalization, demo script | `docs/` |

## 1. One-time setup

**PostgreSQL** — install PostgreSQL 16 or 17 from https://www.postgresql.org/download/windows/
(keep port 5432 and remember the `postgres` password). Then create the app's local role and database.
On a fresh clone, first copy `.env.example` to `.env` and `scripts\create_app_role.example.sql` to
`scripts\create_app_role.sql`, and replace `CHANGE_ME` in both with the same password of your choice.
Both copies are git-ignored.

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -h localhost -f scripts\create_app_role.sql
```

**Python and Node packages** (from the project folder):

```powershell
python -m venv .venv
```
```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```
```powershell
cd frontend; npm install; cd ..
```

**Build the database and demo runs**. This drops and recreates schema `modelpilot`:

```powershell
.\.venv\Scripts\python.exe scripts\setup_db.py
```

## 2. Run

```powershell
.\scripts\start.ps1
```

This starts the API on http://127.0.0.1:8000 (Swagger docs at `/docs`) and the dashboard on
http://localhost:5173.

Tests: `cd backend; ..\.venv\Scripts\python.exe -m pytest -q`

## 3. Using it

1. **Overview**: KPIs, quality leaderboard, the latest recommendation.
2. **Benchmarks → Cold Email - SaaS Prospects**: test cases (JSONB inputs), weighted criteria, participants. Press **Run benchmark**.
3. **Run page**: move the priority sliders (quality / cost / speed / reliability) to see the ranking and explanation change live. **Save** stores it in `comparisons` + `comparison_rankings`. Expand any result to read the email and override a score as a human reviewer.
4. **SQL Reports**: 12 course queries (JOIN, GROUP BY/HAVING, subqueries, EXISTS, window functions, views). The SQL shown is the SQL that runs.
5. The **Acting as** menu switches users. Viewers are read-only, which demonstrates roles.

## 4. Agents

| Adapter | Meaning |
|---|---|
| `simulated` | Deterministic demo agents driven by a profile in `agent_versions.config`. Free and repeatable. Used by the 4 seeded agents. |
| `recorded` | Replays manually entered outputs (`config.recorded_outputs`). |
| `http` | An agent your team hosts: `POST {prompt, input}` → `{output}`. |
| `llm` | A real Claude model via the Anthropic SDK (default `claude-opus-5-5`). Add `ANTHROPIC_API_KEY` to `.env`, activate **LiveLLM Mailer** and add it to a benchmark. **Real calls cost money.** |

Every agent receives the identical prompt from `adapters.build_prompt`. Scores come from transparent rules in
`engine/scorer.py` and can be overridden by a human. Agent and company names in the seed data are fictional.

## 5. Course requirements map

| Requirement | Where |
|---|---|
| ER diagram + cardinalities | `docs/ERD.md` |
| PK / FK / UNIQUE / CHECK, normalization | `database/01_schema.sql`, `docs/NORMALIZATION.md` |
| Triggers, functions, procedures | `database/02_triggers.sql`, `database/04_procedures.sql` |
| Views, JOIN, GROUP BY, aggregates, subqueries | `database/03_views.sql`, `database/06_reports.sql` |
| Transaction recording a run consistently | `engine/runner.py`, `database/07_transaction_demo.sql` |
| Reports: quality, cost, latency, success by agent | Dashboard + SQL Reports page |

## 6. Team responsibilities

- **Saad (Database)**: `database/*`, ERD, normalization, reports
- **Mubashir (Evaluation logic)**: `backend/app/engine/*` (adapters, scorer, recommender, runner), tests
- **Joun (Backend & UI)**: `backend/app/routers/*`, `frontend/*`, integration and validation

## 7. Limitations

ModelPilot can only test agents the team can reach (simulated, recorded, an HTTP endpoint, or an API key).
Rule-based scores are a proxy for quality, so use human review for important decisions. A recommendation holds
for these test cases and priorities, not for every situation. Agent benchmarking already exists as a field.
This project's value is the relational design and a transparent, repeatable comparison.
