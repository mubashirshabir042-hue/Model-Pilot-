-- =====================================================================
-- ModelPilot — 07_transaction_demo.sql
-- Run in psql to demonstrate ACID behaviour live in class:
--   psql -U modelpilot -d modelpilot -h localhost -f database/07_transaction_demo.sql
-- =====================================================================
SET search_path TO modelpilot, public;
\set ON_ERROR_STOP off

-- Look up the IDs used below (CALL arguments cannot contain subqueries)
SELECT version_id AS swift FROM v_agent_catalog WHERE display_name = 'SwiftMail v1.0' \gset
SELECT version_id AS prose FROM v_agent_catalog WHERE display_name = 'ProseCraft v2.0' \gset
SELECT test_case_id AS case1 FROM test_cases WHERE benchmark_id = 1 AND case_number = 1 \gset
SELECT test_case_id AS case2 FROM test_cases WHERE benchmark_id = 1 AND case_number = 2 \gset
SELECT jsonb_object_agg(criterion_id, 6.5)::text AS scores_ok   FROM evaluation_criteria WHERE benchmark_id = 1 \gset
SELECT jsonb_object_agg(criterion_id, 8.5)::text AS scores_good FROM evaluation_criteria WHERE benchmark_id = 1 \gset
SELECT jsonb_object_agg(criterion_id, 15)::text  AS scores_bad  FROM evaluation_criteria WHERE benchmark_id = 1 \gset

\echo '=== Demo 1: a complete run is recorded atomically (COMMIT) ==='
BEGIN;
  SELECT fn_start_run(1, 1, 'manual transaction demo') AS run_id \gset
  -- two agents answer test case #1; each result is stored together with its scores
  CALL sp_record_result(:run_id, :swift, :case1, 1::smallint, 'success', 'Hi Amna, ...',
                        950, 180, 120, NULL, :'scores_ok'::jsonb);
  CALL sp_record_result(:run_id, :prose, :case1, 1::smallint, 'success', 'Hi Amna, ...',
                        2900, 260, 190, NULL, :'scores_good'::jsonb);
  CALL sp_finish_run(:run_id, 'completed');
COMMIT;
SELECT run_id, status, result_count, total_cost_usd FROM v_run_history WHERE run_id = :run_id;
SELECT display_name, avg_quality, avg_cost_usd FROM v_run_agent_summary WHERE run_id = :run_id;

\echo '=== Demo 2: one invalid score (15 on a 0-10 scale) rolls back EVERYTHING ==='
SELECT COUNT(*) AS runs_before FROM benchmark_runs \gset
BEGIN;
  SELECT fn_start_run(1, 1, 'this run must disappear') AS bad_run \gset
  CALL sp_record_result(:bad_run, :swift, :case2, 1::smallint, 'success', 'Hi Daniel, ...',
                        900, 150, 110, NULL, :'scores_bad'::jsonb);
  -- ^ trigger score_valid raises an error -> the transaction is aborted
COMMIT;   -- PostgreSQL turns this COMMIT into a ROLLBACK
SELECT :runs_before AS runs_before, COUNT(*) AS runs_after FROM benchmark_runs;

\echo '=== Demo 3: constraint checks (each statement below must fail) ==='
-- weights of a comparison must sum to 1
INSERT INTO comparisons (run_id, requested_by, weight_quality, weight_cost, weight_latency, weight_success, explanation)
VALUES (:run_id, 1, 0.9, 0.9, 0, 0, 'invalid');
-- a draft benchmark cannot be run
SELECT fn_start_run(2, 1);
-- an agent from another task cannot join this benchmark
INSERT INTO benchmark_participants (benchmark_id, version_id)
SELECT 1, version_id FROM v_agent_catalog WHERE display_name = 'BriefBot v0.9';
-- results cannot be added to a run that is already completed
CALL sp_record_result(:run_id, :swift, :case2, 1::smallint, 'success', 'late', 900, 100, 100, NULL, NULL);

\echo '=== Cleanup: remove the demo run ==='
DELETE FROM benchmark_runs WHERE run_id = :run_id;
