# Normalization and Integrity Design

## 1. Changes from the proposal's 12 tables

| Problem in the 12-table design | Normal form broken | Fix |
|---|---|---|
| Nothing records **which agent versions take part in a benchmark** (an M:N relationship). Storing a list of version IDs inside `benchmarks` would be a repeating group. | 1NF | New junction table **`benchmark_participants (benchmark_id, version_id)`**, composite primary key. |
| A comparison ranks **several** agents. Columns like `rank1_agent, rank2_agent, …` or a list in one cell repeat a group. | 1NF | `comparisons` keeps one row per recommendation (priorities, winner, explanation). New **`comparison_rankings`** holds one row per ranked version. |

## 2. Functional dependencies and normal forms (key tables)

**agent_versions** — `version_id → agent_id, version_label, adapter_type, …, cost_per_1k_*`;
candidate key `(agent_id, version_label)`. Agent facts (name, provider, task) live only in `agents`,
so no transitive dependency `version_id → agent_id → provider`. **3NF / BCNF.**

**agent_run_results** — key `result_id`; candidate key `(run_id, version_id, test_case_id, attempt_no)`.
Every non-key column (status, latency, tokens, cost, output) describes that one attempt. Benchmark of
the result is *not* stored (it is derivable `run_id → benchmark_id`), avoiding a transitive dependency.
**3NF / BCNF.**

**quality_scores** — key `score_id`; candidate key `(result_id, criterion_id)`. Criterion weight and
scale stay in `evaluation_criteria`, not copied into each score. **3NF / BCNF.**

**test_cases** — `input_payload` is JSONB. It is treated as one atomic value (the input document given to
the agent, never queried column-by-column by the DB design), so 1NF holds. Different task categories need
different input shapes, which is why a fixed set of columns was not used.

## 3. Deliberate, documented redundancy

**comparison_rankings** stores `avg_quality, avg_cost_usd, avg_latency_ms, success_rate` even though they
can be recomputed from `agent_run_results`. This is a **historical snapshot**: if a reviewer later
overrides a score, older recommendations must still show the numbers that justified them. The live values
are always available from view `v_run_agent_summary`.

**agent_run_results.estimated_cost_usd** is computed by `fn_estimate_cost` from tokens × the version's
price at run time. Prices can change later; the cost actually incurred must not.

## 4. Integrity rules

| Rule | Mechanism |
|---|---|
| Valid email, role, status, difficulty, adapter values | `CHECK` |
| Unique names per scope (agent per task, benchmark per project, criterion per benchmark …) | `UNIQUE` |
| Weights in (0,1]; comparison weights sum to 1; max_score > min_score; non-negative cost/latency/tokens | `CHECK` |
| `http` agents need an endpoint, `llm` agents need a model | `CHECK` |
| Failed results must carry an error message; human scores must name the reviewer | `CHECK` |
| Run timestamps ordered; finished runs have `finished_at` | `CHECK` + trigger `run_finish_stamp` |
| Only versions of the benchmark's task (or general-purpose agents with no task) can participate | trigger `participant_task_match` |
| A result's test case belongs to the run's benchmark, and its version participates | trigger `result_consistency` |
| Results only while a run is `running` | trigger `result_run_open` |
| Score inside the criterion's scale; criterion of the same benchmark | trigger `score_valid` |
| Rank #1 equals the recommended version | trigger `ranking_matches_recommendation` |
| A run may start only if the benchmark is active, has ≥2 participants, test cases, and weights summing to 1 | function `fn_start_run` |

## 5. Transactions

1. **Recording a run** (`backend/app/engine/runner.py::run_benchmark`): `fn_start_run` → for every
   version × test case × attempt `CALL sp_record_result` (result + all its scores) → `sp_finish_run`, all in
   **one transaction**. Any error (e.g. an out-of-range score rejected by a trigger) rolls back the whole run.
   A separate short transaction then logs a `failed` run row for auditing.
2. **Saving a comparison** (`create_comparison`): one `comparisons` row + N `comparison_rankings` rows, one
   transaction.
3. **Human review** (`PUT /api/results/{id}/scores`): `INSERT … ON CONFLICT … DO UPDATE` (upsert).

`database/07_transaction_demo.sql` shows COMMIT and an automatic ROLLBACK live in `psql`.
