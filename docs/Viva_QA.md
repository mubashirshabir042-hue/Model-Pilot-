# ModelPilot – Viva Questions and Answers (CSC204 Database Systems)

## A. Project overview

**1. What is ModelPilot?**
A web app that benchmarks AI agents fairly. Every agent gets the same test cases, each answer is scored out of 10 by fixed rules, and the system recommends the best agent for the user's priorities (quality, cost, speed, reliability).

**2. Why did you need a database for this?**
Many related records must stay consistent: users, agents, versions, benchmarks, test cases, runs, results, scores and recommendations. A relational database gives keys, constraints, triggers, transactions and SQL reports over all of it.

**3. What is the tech stack?**
- Database: PostgreSQL 19, schema `modelpilot`.
- Backend: Python FastAPI with psycopg 3 and raw SQL (no ORM).
- Frontend: React + Vite, with Recharts for charts.

**4. Why raw SQL instead of an ORM?**
It's a database course: we wanted to write and show the SQL ourselves (joins, views, procedures, triggers) and keep full control of the queries.

## B. Database design

**5. How many tables are there? Name them.**
14 tables:
- users, projects, tasks
- agents, agent_versions
- benchmarks, benchmark_participants, test_cases, evaluation_criteria
- benchmark_runs, agent_run_results, quality_scores
- comparisons, comparison_rankings

**6. Explain the main entities and relationships.**
- A user owns projects.
- A **task** (e.g. Cold Email) has many benchmarks.
- An **agent** has many **versions**.
- A **benchmark** has many test cases and evaluation criteria, and many versions join it through **benchmark_participants** (M:N bridge).
- A **run** of a benchmark produces **agent_run_results** (one per version × test case × attempt), and each result gets **quality_scores** per criterion.
- A **comparison** stores the user's weights and the recommended version, and **comparison_rankings** stores every version's rank.

**7. Which relationships are many-to-many and how are they resolved?**
- Benchmarks ↔ agent versions, through `benchmark_participants`.
- Results ↔ criteria, through `quality_scores`.
- Comparisons ↔ versions, through `comparison_rankings`.

**8. Why are agents and agent_versions separate tables?**
One agent (e.g. ProseCraft) can have several versions (v1.0, v2.0) with different models, prices and settings. Keeping the agent name, provider and owner once in `agents` avoids repeating them and lets us compare versions of the same agent.

**9. What normal form is the schema in?**
3NF / BCNF. Every non-key column depends on the whole key and nothing but the key. For example, the provider is stored in `agents`, not in `agent_versions`, so there is no transitive dependency version_id → agent_id → provider. Criterion weights live in `evaluation_criteria`, not copied into every score.

**10. Give an example of a 1NF / 2NF / 3NF violation you avoided.**
- **1NF:** a "scores" column holding "8,7,9". Instead each score is its own row in `quality_scores`.
- **2NF:** in quality_scores (result_id, criterion_id), storing the criterion name would depend only on criterion_id. It stays in `evaluation_criteria`.
- **3NF:** storing the provider in agent_versions. It stays in `agents`.

**11. What kinds of keys and constraints do you use?**
- **Keys:** surrogate primary keys, foreign keys, and UNIQUE constraints (e.g. one score per result + criterion).
- **CHECK constraints:**
  - email format by regex
  - role IN ('admin','evaluator','viewer')
  - adapter_type IN (...)
  - prices ≥ 0
  - scores in range
  - an online model must have a URL and a model name
- **NOT NULL** and **DEFAULT** values.
- **Partial unique index:** `uq_agent_general_name` keeps general-purpose agent names unique only where task_id IS NULL.

**12. What do ON DELETE RESTRICT and CASCADE mean here?**
- **RESTRICT:** you can't delete a user who still owns projects or agents, so history isn't lost.
- **CASCADE:** deleting an agent removes its versions, because versions can't exist without their agent.

**13. Why is agents.task_id nullable?**
NULL means a general-purpose agent (an online model like Llama or Gemini) that can join a benchmark of any task. A non-NULL task_id means a task-specific agent.

**14. Why JSONB for test-case input?**
Each task needs different fields (an email needs prospect_name and company, SQL needs a schema and a question). JSONB stores flexible input in one table while still being queryable in PostgreSQL.

**15. Did you make an ER diagram?**
Yes, in Chen notation (entities, attributes, diamonds for relationships, cardinalities), saved as PDF and PNG in `docs/`.

## C. SQL objects: views, triggers, functions, procedures

**16. How many views are there and why use views?**
9 views. They hide complex joins and aggregates so the backend and reports use simple SELECTs, and the logic lives in one place:
- v_agent_catalog
- v_result_quality
- v_run_agent_summary
- v_run_normalized_metrics
- v_criterion_breakdown
- v_agent_overall_performance
- v_benchmark_overview
- v_run_history
- v_comparison_summary

**17. How is an answer's quality computed?**
In `v_result_quality`: SUM(weight × score) / SUM(weight) over the criteria that were scored. It's a weighted average out of 10. Old runs stay valid even when new criteria are added.

**18. Where do you use window functions?**
`v_run_normalized_metrics` uses `RANK() OVER (PARTITION BY run_id ORDER BY avg_quality DESC)`, and the same for cost and latency, plus MIN/MAX OVER to scale metrics 0–1 inside each run.

**19. What triggers do you have?**
Six:
- `trg_participant_task_match`: a task-specific agent can't join another task's benchmark.
- `trg_result_consistency`: a result's version must be a participant of that run's benchmark.
- `trg_result_run_open`: no new results once a run is finished.
- `trg_score_valid`: a score must be within the criterion's scale, and the criterion must belong to the same benchmark.
- `trg_run_finish_stamp`: sets finished_at automatically when the status becomes completed or failed.
- `trg_ranking_matches_recommendation`: the rank-1 version must equal the comparison's recommended version.

**20. Why put rules in triggers and not only in Python?**
The database is the single source of truth. Even if someone inserts data from pgAdmin or another program, the rules still hold.

**21. What functions and procedures are there?**
- `fn_estimate_cost(version, in_tokens, out_tokens)`: cost from the version's prices.
- `fn_start_run(benchmark, user, notes)`: checks the benchmark is ready (≥ 2 participants, criteria weights sum to 1) and creates the run.
- `sp_record_result(...)`: inserts one result with its cost.
- `sp_finish_run(run, status)`: closes the run.

**22. Difference between a function and a procedure in PostgreSQL?**
- A **function** returns a value and is called inside SELECT.
- A **procedure** is called with CALL, returns nothing directly, and can control transactions.

**23. How do you use transactions?**
A whole benchmark run (fn_start_run → many sp_record_result → sp_finish_run) happens in **one transaction**. If anything fails, everything rolls back, so there is never a half-finished run (atomicity).

**24. Explain ACID with your project.**
- **Atomicity:** a run is saved fully or not at all.
- **Consistency:** constraints and triggers keep the data valid.
- **Isolation:** two users running benchmarks don't see each other's half-written data.
- **Durability:** once committed, results survive a restart.

**25. Do you use indexes?**
Yes: primary keys and foreign-key lookups (e.g. results by run), unique indexes and the partial unique index. They speed up the joins the views do.

**26. How do you prevent SQL injection?**
All queries use parameters (`%s` placeholders in psycopg). User input is never pasted into SQL text. The SQL Reports page runs only fixed, pre-written report queries.

## D. Backend (FastAPI)

**27. What does the backend do?**
It is a REST API between React and PostgreSQL:
- validates input with Pydantic schemas
- runs SQL
- calls agents through adapters
- scores answers
- stores the recommendation

**28. What are the main API routes?**
- `catalog.py`: users, tasks, projects, agents, versions
- `benchmarks.py`: benchmarks, test cases, criteria, participants
- `runs.py`: start a run, results, comparisons, presets
- `reports.py`: SQL reports

**29. What is an adapter?**
A class that knows how to talk to one kind of agent and returns the same output (text, status, latency, tokens):
- **simulated:** demo agents built in code
- **recorded:** saved answers
- **http:** your own endpoint
- **llm:** Claude
- **openai_compatible:** any online model API, such as Groq, Gemini or OpenRouter

**30. How does the online model adapter work?**
It sends POST `{API URL}/chat/completions` with the model id, a system prompt and the task prompt, plus `Authorization: Bearer <key>`. It reads the reply text and token usage, removes "thinking" text, and returns it to be scored. It retries once if the connection drops, and waits and retries if the free plan is busy (429).

**31. How is an answer scored?**
`scorer.py` has a rule per criterion that gives 0–10. For example, cold emails are judged on 11 rules:
- personalization, clarity, call to action, professional tone, conciseness
- greeting & sign-off, value proposition, role relevance
- customer focus, jargon-free, one clear ask

A human can override any score on the run page; it's saved with scored_by = 'human'.

**32. How does the recommendation work?**
1. Cost and latency are normalized 0–1 inside the run.
2. Final score = w_quality·quality + w_cost·(cheapness) + w_latency·(speed) + w_success·success_rate.
3. Presets:
   - Balanced: .4 / .2 / .2 / .2
   - Best quality: .7 / .1 / .1 / .1
   - Cheapest: .25 / .5 / .1 / .15
   - Fastest: .25 / .1 / .5 / .15
4. The highest score wins, and a plain-English explanation is saved.

**33. What are simulated agents?**
Not real AI. Python code builds answers from pre-written sentence templates, filling names from the test case with f-strings. Dice rolls (seeded, so repeatable) choose good or bad sentences according to each agent's profile. They let us test the whole database for free and offline.

**34. Where is the API key stored? Is it safe?**
It's stored in the version's `config` (JSONB) in the database and is never returned by any API response or page. The database password is in `.env`, which is git-ignored.

**35. How did you test the backend?**
22 pytest tests: task kits, scoring rules, the online adapter (request format, missing key, rate limit retry, dropped connection, thinking-text removal, unsafe key names), plus end-to-end runs against a fake model server.

## E. Frontend (React)

**36. What pages are there?**
- **Overview** (Dashboard): totals, charts, 3-step guide
- **Benchmarks** and benchmark detail: test cases, criteria, participants, run button
- **Results** (Runs) and run detail: metrics table, priority sliders, recommendation, every answer, hand re-scoring
- **Agents**: register an agent or online model
- **SQL Reports**: shows the SQL and result of each report

**37. How does the frontend talk to the backend?**
With `fetch` calls to `/api/...`. The Vite dev server proxies them to FastAPI on port 8000, and the JSON responses are shown in tables and Recharts charts.

**38. What happens when I move the priority sliders?**
Each move updates the weights state and the page calls `/runs/{id}/preview`, so the backend recomputes the ranking live without saving it. Pressing **Save** calls `/runs/{id}/compare`, which saves a new comparison and its ranking rows in the database.

**39. What is state in React and where do you use it?**
Data that changes the screen, e.g. form fields in Agents, the selected weights, loaded runs. Stored with `useState` and loaded with `useEffect`. The theme (light/dark) is saved in localStorage.

**40. Why Vite?**
A fast dev server with instant reload and a simple production build.

## F. General / tricky questions

**41. What happens if two agents tie?**
In the views RANK() gives them the same rank. The recommender breaks a tie by higher average quality, then by the lower version id, so the result is always the same.

**42. What if an agent fails or times out?**
The result is saved with status timeout, error or failed and no quality score. It lowers that agent's success rate, which is one of the four weights.

**43. Can a benchmark run with one agent?**
No. `fn_start_run` requires at least 2 participants, because a comparison needs two.

**44. How would you scale this?**
- Run agents in parallel with a job queue.
- Add more indexes and partitioning on results.
- Cache report views as materialized views.

**45. What was the hardest part?**
Keeping the rules consistent in the database: triggers for the task match and closed runs, and the weighted-quality view that stays correct when criteria change. Plus connecting real online models safely without exposing keys.

**46. What would you improve?**
- AI-assisted scoring for meaning, not only rules.
- Parallel runs.
- User login with hashed passwords.
- An audit table that logs who changed what.
