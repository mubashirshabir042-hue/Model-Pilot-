-- =====================================================================
-- ModelPilot — 02_triggers.sql
-- Business rules that span several tables (cannot be a simple CHECK)
-- =====================================================================
SET search_path TO modelpilot, public;

-- ---------------------------------------------------------------------
-- R1. A version may only join a benchmark of the SAME task category.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_participant_task_match() RETURNS trigger AS $$
DECLARE
    v_agent_task INT;
    v_bench_task INT;
BEGIN
    SELECT a.task_id INTO v_agent_task
      FROM agent_versions av JOIN agents a ON a.agent_id = av.agent_id
     WHERE av.version_id = NEW.version_id;

    SELECT task_id INTO v_bench_task FROM benchmarks WHERE benchmark_id = NEW.benchmark_id;

    IF v_agent_task IS DISTINCT FROM v_bench_task THEN
        RAISE EXCEPTION 'Agent version % (task %) cannot join benchmark % (task %)',
            NEW.version_id, v_agent_task, NEW.benchmark_id, v_bench_task
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER participant_task_match
BEFORE INSERT OR UPDATE ON benchmark_participants
FOR EACH ROW EXECUTE FUNCTION trg_participant_task_match();

-- ---------------------------------------------------------------------
-- R2. A result must use a test case of the run's benchmark and a
--     version that participates in that benchmark.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_result_consistency() RETURNS trigger AS $$
DECLARE
    v_run_bench  INT;
    v_case_bench INT;
BEGIN
    SELECT benchmark_id INTO v_run_bench  FROM benchmark_runs WHERE run_id = NEW.run_id;
    SELECT benchmark_id INTO v_case_bench FROM test_cases     WHERE test_case_id = NEW.test_case_id;

    IF v_run_bench IS DISTINCT FROM v_case_bench THEN
        RAISE EXCEPTION 'Test case % does not belong to the benchmark of run %',
            NEW.test_case_id, NEW.run_id USING ERRCODE = 'check_violation';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM benchmark_participants
                    WHERE benchmark_id = v_run_bench AND version_id = NEW.version_id) THEN
        RAISE EXCEPTION 'Agent version % is not a participant of benchmark %',
            NEW.version_id, v_run_bench USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER result_consistency
BEFORE INSERT OR UPDATE ON agent_run_results
FOR EACH ROW EXECUTE FUNCTION trg_result_consistency();

-- ---------------------------------------------------------------------
-- R3. A score must fall inside its criterion's scale, and the criterion
--     must belong to the same benchmark as the scored result.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_score_valid() RETURNS trigger AS $$
DECLARE
    c evaluation_criteria%ROWTYPE;
    v_result_bench INT;
BEGIN
    SELECT * INTO c FROM evaluation_criteria WHERE criterion_id = NEW.criterion_id;

    IF NEW.score < c.min_score OR NEW.score > c.max_score THEN
        RAISE EXCEPTION 'Score % outside range [% , %] of criterion "%"',
            NEW.score, c.min_score, c.max_score, c.name USING ERRCODE = 'check_violation';
    END IF;

    SELECT br.benchmark_id INTO v_result_bench
      FROM agent_run_results r JOIN benchmark_runs br ON br.run_id = r.run_id
     WHERE r.result_id = NEW.result_id;

    IF v_result_bench IS DISTINCT FROM c.benchmark_id THEN
        RAISE EXCEPTION 'Criterion % belongs to a different benchmark', NEW.criterion_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER score_valid
BEFORE INSERT OR UPDATE ON quality_scores
FOR EACH ROW EXECUTE FUNCTION trg_score_valid();

-- ---------------------------------------------------------------------
-- R4. Closing a run stamps finished_at automatically.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_run_finish_stamp() RETURNS trigger AS $$
BEGIN
    IF NEW.status IN ('completed', 'failed') AND NEW.finished_at IS NULL THEN
        -- clock_timestamp(), not now(): a whole run is one transaction and now()
        -- returns the transaction's start time, which would make every duration 0.
        NEW.finished_at := clock_timestamp();
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER run_finish_stamp
BEFORE UPDATE ON benchmark_runs
FOR EACH ROW EXECUTE FUNCTION trg_run_finish_stamp();

-- ---------------------------------------------------------------------
-- R5. Results can only be added while the run is 'running'.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_result_run_open() RETURNS trigger AS $$
BEGIN
    IF (SELECT status FROM benchmark_runs WHERE run_id = NEW.run_id) <> 'running' THEN
        RAISE EXCEPTION 'Run % is not running; results cannot be recorded', NEW.run_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER result_run_open
BEFORE INSERT ON agent_run_results
FOR EACH ROW EXECUTE FUNCTION trg_result_run_open();

-- ---------------------------------------------------------------------
-- R6. A recommended version must be ranked #1 in its comparison
--     (checked when rankings are inserted).
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_ranking_matches_recommendation() RETURNS trigger AS $$
BEGIN
    IF NEW.rank_position = 1 AND EXISTS (
        SELECT 1 FROM comparisons
         WHERE comparison_id = NEW.comparison_id
           AND recommended_version_id IS DISTINCT FROM NEW.version_id) THEN
        RAISE EXCEPTION 'Rank #1 (version %) differs from the recommended version', NEW.version_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER ranking_matches_recommendation
BEFORE INSERT OR UPDATE ON comparison_rankings
FOR EACH ROW EXECUTE FUNCTION trg_ranking_matches_recommendation();
