# ModelPilot — AI Agent Benchmarking and Comparison System

CSC204 Database Systems semester project · Saad Sajjad (25SP-033-AI), Mubashir (25SP-031-AI), Joun (25SP-030-AI)

ModelPilot gives several AI agents the **same task and the same inputs**. It records quality, cost, latency
and errors in PostgreSQL, then recommends an agent **for the user's chosen priorities** and explains the
trade-offs. It benchmarks agents of any task category. The demo data has six task categories and
17 benchmarks (16 active), each with competing agents: **cold-email generation**, **text summarization**,
**customer-support replies**, **SQL query generation**, **review sentiment classification** and
**product descriptions** (`database/05_seed.sql` + `database/08_more_benchmarks.sql`).

| Layer | Tech | Where |
|---|---|---|
| Database | PostgreSQL 15+ (14 tables, 9 views, 6 triggers, functions/procedures) | `database/` |
| Evaluation engine | Python: agent adapters, per-task kits (prompt + scoring rules), weighted recommender | `backend/app/engine/` |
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

1. **Overview**: a three-step "how it works" guide; filter by task; KPI tiles with sparklines; a run trend chart (outcomes, quality, success, cost, latency); a getting-started checklist; the result-outcome donut; the latest recommendation with its score gauge; recent activity and the top agents. The top bar has global search and a bell for things that need attention; the sidebar has a dark mode switch (light is the default).
2. **Benchmarks**: pick *Cold Email - SaaS Prospects*, *Summarization - Company Reports* or *Support Reply - E-commerce Tickets*. Each shows test cases (JSONB inputs), weighted criteria and participants. Press **Run benchmark**. The **Task categories** card at the bottom lists every task and lets you add a new one.
3. **Run page**: move the priority sliders (quality / cost / speed / reliability) to see the ranking and explanation change live. **Save** stores it in `comparisons` + `comparison_rankings`. Expand any result to read the agent's output and override a score as a human reviewer.
4. **SQL Reports**: 12 course queries (JOIN, GROUP BY/HAVING, subqueries, EXISTS, window functions, views). The SQL shown is the SQL that runs.
5. The **Acting as** menu switches users. Viewers are read-only, which demonstrates roles.

## 4. Task categories

The database is task-agnostic: a task is a row in `tasks`, test inputs are JSONB, and criteria are rows.
What differs per task lives in one **task kit** in `backend/app/engine/task_kits.py`: the prompt every agent
receives, the scoring rule for each criterion name, the simulated demo agent, and an input template.

| Task | Input (JSONB) | Auto-scored criteria |
|---|---|---|
| Cold Email Generation | prospect, company, pain point, product, goal | Personalization, Clarity, Call To Action, Professional Tone, Conciseness, Greeting & Sign-Off, Value Proposition, Role Relevance, Customer Focus, Jargon-Free, One Clear Ask (`database/09_cold_email_rules.sql`) |
| Text Summarization | document, key points, word limit | Coverage, Faithfulness, Conciseness, Readability |
| Support Reply | customer, order, issue, resolution steps | Empathy, Resolution, Personalization, Professional Tone, Conciseness |
| SQL Query Generation | question, schema, reference SQL, required clauses and tables | Correctness, Valid Syntax, Readability, Conciseness |
| Review Sentiment Classification | review, expected label, aspects | Accuracy, Explanation, Format, Conciseness |
| Product Description | product name, features, audience, word limit | Feature Coverage, Audience Fit, Professional Tone, Conciseness |
| *any new task* | any JSON object (optional `max_words`) | Relevance, Clarity/Readability, Conciseness, Professional Tone (generic kit) |

A task added from the UI works at once with the generic kit. Criteria with other names are scored by a
human reviewer. A version can only join a benchmark of its own task (trigger `participant_task_match`), unless its agent has no task (`agents.task_id` NULL): such general-purpose agents, e.g. online models, can join any benchmark.

## 5. Agents

| Adapter | Meaning |
|---|---|
| `simulated` | Deterministic demo agents driven by a profile in `agent_versions.config`. Free and repeatable. Used by all seeded demo agents (4 per benchmark). |
| `recorded` | Replays manually entered outputs (`config.recorded_outputs`). |
| `http` | An agent your team hosts: `POST {prompt, input}` → `{output}`. |
| `llm` | A real Claude model via the Anthropic SDK (default `claude-opus-5-5`). One per task: **LiveLLM Mailer**, **LiveLLM Summarizer**, **LiveLLM Support**. Add `ANTHROPIC_API_KEY` to `.env` and rerun `setup_db.py` (or activate one and add it to a benchmark). **Real calls cost money.** |
| `openai_compatible` | Any OpenAI-style online API (Groq, Google AI Studio/Gemini, OpenRouter, Cerebras, SambaNova, NVIDIA, Hugging Face, Mistral). In the form pick **Online model API**, choose a service, type the model id. Paste the key in the form's **API key** box: it is saved in `agent_versions.config.api_key` and never returned by the API (anyone with direct database access can read it, so use free keys). Alternatively `config.api_key_env` can name a `.env` variable (must end in `_API_KEY`, `_KEY` or `_TOKEN`). Many services have free plans; see `docs/register_agent_values.txt`. |

Every agent in a benchmark receives the identical prompt from its task kit. Scores come from transparent rules
(`engine/scorer.py`, `engine/task_kits.py`) and can be overridden by a human. Agent and company names in the seed data are fictional.

## 6. Course requirements map

| Requirement | Where |
|---|---|
| ER diagram + cardinalities | `docs/ERD.md` |
| PK / FK / UNIQUE / CHECK, normalization | `database/01_schema.sql`, `docs/NORMALIZATION.md` |
| Triggers, functions, procedures | `database/02_triggers.sql`, `database/04_procedures.sql` |
| Views, JOIN, GROUP BY, aggregates, subqueries | `database/03_views.sql`, `database/06_reports.sql` |
| Transaction recording a run consistently | `engine/runner.py`, `database/07_transaction_demo.sql` |
| Reports: quality, cost, latency, success by agent | Dashboard + SQL Reports page |

## 7. Team responsibilities

- **Saad (Database)**: `database/*`, ERD, normalization, reports
- **Mubashir (Evaluation logic)**: `backend/app/engine/*` (adapters, scorer, recommender, runner), tests
- **Joun (Backend & UI)**: `backend/app/routers/*`, `frontend/*`, integration and validation

## 8. Limitations

ModelPilot can only test agents the team can reach (simulated, recorded, an HTTP endpoint, or an API key).
Rule-based scores are a proxy for quality, so use human review for important decisions. A recommendation holds
for these test cases and priorities, not for every situation. Agent benchmarking already exists as a field.
This project's value is the relational design and a transparent, repeatable comparison.
