-- =====================================================================
-- ModelPilot — 04_procedures.sql
-- PL/pgSQL functions and procedures used inside transactions
-- =====================================================================
SET search_path TO modelpilot, public;

-- ---------------------------------------------------------------------
-- F1. Estimated cost of one call from token counts and version pricing
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_estimate_cost(p_version_id INT, p_in_tokens INT, p_out_tokens INT)
RETURNS NUMERIC(10,6) LANGUAGE sql STABLE AS $$
    SELECT ROUND(p_in_tokens  / 1000.0 * cost_per_1k_input_tokens
               + p_out_tokens / 1000.0 * cost_per_1k_output_tokens, 6)
      FROM agent_versions WHERE version_id = p_version_id;
$$;

-- ---------------------------------------------------------------------
-- F2. Start a run after validating that the benchmark is runnable.
--     Returns the new run_id. Must be called inside the run transaction.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_start_run(p_benchmark_id INT, p_user_id INT, p_notes TEXT DEFAULT NULL)
RETURNS INT LANGUAGE plpgsql AS $$
DECLARE
    v_status       VARCHAR;
    v_weight_total NUMERIC;
    v_run_id       INT;
BEGIN
    SELECT status INTO v_status FROM benchmarks WHERE benchmark_id = p_benchmark_id FOR SHARE;
    IF v_status IS NULL THEN
        RAISE EXCEPTION 'Benchmark % does not exist', p_benchmark_id;
    ELSIF v_status <> 'active' THEN
        RAISE EXCEPTION 'Benchmark % is %, only active benchmarks can run', p_benchmark_id, v_status;
    END IF;

    IF (SELECT COUNT(*) FROM benchmark_participants WHERE benchmark_id = p_benchmark_id) < 2 THEN
        RAISE EXCEPTION 'A comparison needs at least 2 participating agent versions';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM test_cases WHERE benchmark_id = p_benchmark_id) THEN
        RAISE EXCEPTION 'Benchmark % has no test cases', p_benchmark_id;
    END IF;

    SELECT COALESCE(SUM(weight), 0) INTO v_weight_total
      FROM evaluation_criteria WHERE benchmark_id = p_benchmark_id;
    IF abs(v_weight_total - 1) > 0.01 THEN
        RAISE EXCEPTION 'Criteria weights of benchmark % sum to %, expected 1.0',
            p_benchmark_id, v_weight_total;
    END IF;

    INSERT INTO benchmark_runs (benchmark_id, triggered_by, status, notes)
    VALUES (p_benchmark_id, p_user_id, 'running', p_notes)
    RETURNING run_id INTO v_run_id;

    RETURN v_run_id;
END;
$$;

-- ---------------------------------------------------------------------
-- P1. Record one agent result AND all its criterion scores atomically.
--     p_scores is a JSON object  {"<criterion_id>": score, ...}
--     If any score is invalid the whole call fails (and the caller's
--     transaction rolls back), so a result never exists half-scored.
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_record_result(
    p_run_id      INT,
    p_version_id  INT,
    p_test_case   INT,
    p_attempt     SMALLINT,
    p_status      VARCHAR,
    p_output      TEXT,
    p_latency_ms  INT,
    p_in_tokens   INT,
    p_out_tokens  INT,
    p_error       TEXT,
    p_scores      JSONB,
    INOUT p_result_id BIGINT DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE
    k TEXT;
    v NUMERIC;
BEGIN
    INSERT INTO agent_run_results (run_id, version_id, test_case_id, attempt_no, status,
                                   output_text, latency_ms, input_tokens, output_tokens,
                                   estimated_cost_usd, error_message)
    VALUES (p_run_id, p_version_id, p_test_case, p_attempt, p_status,
            p_output, p_latency_ms, p_in_tokens, p_out_tokens,
            fn_estimate_cost(p_version_id, p_in_tokens, p_out_tokens), p_error)
    RETURNING result_id INTO p_result_id;

    IF p_status = 'success' AND p_scores IS NOT NULL THEN
        FOR k, v IN SELECT key, value::numeric FROM jsonb_each_text(p_scores) LOOP
            INSERT INTO quality_scores (result_id, criterion_id, score, scored_by)
            VALUES (p_result_id, k::int, v, 'auto');
        END LOOP;
    END IF;
END;
$$;

-- ---------------------------------------------------------------------
-- P2. Close a run. A run with zero results cannot be marked completed.
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_finish_run(p_run_id INT, p_status VARCHAR, p_notes TEXT DEFAULT NULL)
LANGUAGE plpgsql AS $$
BEGIN
    IF p_status = 'completed'
       AND NOT EXISTS (SELECT 1 FROM agent_run_results WHERE run_id = p_run_id) THEN
        RAISE EXCEPTION 'Run % has no results and cannot be completed', p_run_id;
    END IF;

    UPDATE benchmark_runs
       SET status = p_status,
           notes  = COALESCE(p_notes, notes)
     WHERE run_id = p_run_id;
END;
$$;
