-- =====================================================================
-- ModelPilot : AI Agent Benchmarking and Comparison System
-- CSC204 Database Systems — 01_schema.sql
-- 14 tables (12 from the proposal + 2 normalization tables)
-- Target: PostgreSQL 15+
-- =====================================================================

DROP SCHEMA IF EXISTS modelpilot CASCADE;
CREATE SCHEMA modelpilot;
SET search_path TO modelpilot, public;

-- ---------------------------------------------------------------------
-- 1. USERS : user accounts and roles
-- ---------------------------------------------------------------------
CREATE TABLE users (
    user_id     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name   VARCHAR(100) NOT NULL,
    email       VARCHAR(150) NOT NULL UNIQUE
                CHECK (email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    role        VARCHAR(20)  NOT NULL DEFAULT 'evaluator'
                CHECK (role IN ('admin', 'evaluator', 'viewer')),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 2. PROJECTS : evaluation workspaces owned by a user
-- ---------------------------------------------------------------------
CREATE TABLE projects (
    project_id  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id    INT NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
    name        VARCHAR(120) NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_project_owner_name UNIQUE (owner_id, name)
);

-- ---------------------------------------------------------------------
-- 3. TASKS : task categories (cold-email generation, summarization ...)
-- ---------------------------------------------------------------------
CREATE TABLE tasks (
    task_id     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    output_type VARCHAR(30) NOT NULL DEFAULT 'text'
                CHECK (output_type IN ('text', 'json', 'code', 'label'))
);

-- ---------------------------------------------------------------------
-- 4. AGENTS : registered AI agents. A specialised agent is built for one task
--    category; task_id NULL = a general-purpose agent (e.g. an online LLM)
--    that may join benchmarks of ANY task.
-- ---------------------------------------------------------------------
CREATE TABLE agents (
    agent_id    INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id     INT REFERENCES tasks(task_id) ON DELETE RESTRICT,   -- NULL = any task
    created_by  INT NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
    name        VARCHAR(100) NOT NULL,
    provider    VARCHAR(100) NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_agent_task_name UNIQUE (task_id, name)
);
-- UNIQUE treats NULLs as different, so general-purpose agent names need their own rule
CREATE UNIQUE INDEX uq_agent_general_name ON agents(name) WHERE task_id IS NULL;

-- ---------------------------------------------------------------------
-- 5. AGENT_VERSIONS : versions + configuration of each agent
-- ---------------------------------------------------------------------
CREATE TABLE agent_versions (
    version_id                INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    agent_id                  INT NOT NULL REFERENCES agents(agent_id) ON DELETE CASCADE,
    version_label             VARCHAR(30) NOT NULL,
    adapter_type              VARCHAR(20) NOT NULL
                              CHECK (adapter_type IN ('simulated', 'recorded', 'http', 'llm', 'openai_compatible')),
    endpoint_url              VARCHAR(255),
    model_name                VARCHAR(100),
    config                    JSONB NOT NULL DEFAULT '{}'::jsonb,
    cost_per_1k_input_tokens  NUMERIC(10,6) NOT NULL DEFAULT 0 CHECK (cost_per_1k_input_tokens  >= 0),
    cost_per_1k_output_tokens NUMERIC(10,6) NOT NULL DEFAULT 0 CHECK (cost_per_1k_output_tokens >= 0),
    is_active                 BOOLEAN NOT NULL DEFAULT TRUE,
    released_at               DATE NOT NULL DEFAULT CURRENT_DATE,
    CONSTRAINT uq_agent_version UNIQUE (agent_id, version_label),
    -- an http agent must say where it lives
    CONSTRAINT ck_http_has_endpoint CHECK (adapter_type <> 'http' OR endpoint_url IS NOT NULL),
    -- an llm agent must name its model
    CONSTRAINT ck_llm_has_model     CHECK (adapter_type <> 'llm'  OR model_name   IS NOT NULL),
    -- an OpenAI-compatible API (Groq, Gemini, OpenRouter ...) needs both its URL and a model name
    CONSTRAINT ck_openai_has_url_model CHECK (adapter_type <> 'openai_compatible'
                                              OR (endpoint_url IS NOT NULL AND model_name IS NOT NULL))
);

-- ---------------------------------------------------------------------
-- 6. BENCHMARKS : benchmark definitions inside a project
-- ---------------------------------------------------------------------
CREATE TABLE benchmarks (
    benchmark_id    INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id      INT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    task_id         INT NOT NULL REFERENCES tasks(task_id) ON DELETE RESTRICT,
    name            VARCHAR(120) NOT NULL,
    goal            TEXT,
    repetitions     SMALLINT NOT NULL DEFAULT 1 CHECK (repetitions BETWEEN 1 AND 10),
    timeout_seconds INT NOT NULL DEFAULT 60 CHECK (timeout_seconds > 0),
    status          VARCHAR(20) NOT NULL DEFAULT 'draft'
                    CHECK (status IN ('draft', 'active', 'archived')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_benchmark_project_name UNIQUE (project_id, name)
);

-- ---------------------------------------------------------------------
-- 6b. BENCHMARK_PARTICIPANTS : M:N Benchmarks <-> AgentVersions
--     (added for normalization: which versions compete in a benchmark)
-- ---------------------------------------------------------------------
CREATE TABLE benchmark_participants (
    benchmark_id INT NOT NULL REFERENCES benchmarks(benchmark_id) ON DELETE CASCADE,
    version_id   INT NOT NULL REFERENCES agent_versions(version_id) ON DELETE RESTRICT,
    added_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (benchmark_id, version_id)
);

-- ---------------------------------------------------------------------
-- 7. TEST_CASES : standardized inputs for a benchmark
-- ---------------------------------------------------------------------
CREATE TABLE test_cases (
    test_case_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    benchmark_id   INT NOT NULL REFERENCES benchmarks(benchmark_id) ON DELETE CASCADE,
    case_number    SMALLINT NOT NULL CHECK (case_number > 0),
    title          VARCHAR(150) NOT NULL,
    input_payload  JSONB NOT NULL,
    expected_notes TEXT,
    difficulty     VARCHAR(10) NOT NULL DEFAULT 'medium'
                   CHECK (difficulty IN ('easy', 'medium', 'hard')),
    CONSTRAINT uq_case_number UNIQUE (benchmark_id, case_number)
);

-- ---------------------------------------------------------------------
-- 8. EVALUATION_CRITERIA : quality criteria, weights and scale
-- ---------------------------------------------------------------------
CREATE TABLE evaluation_criteria (
    criterion_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    benchmark_id   INT NOT NULL REFERENCES benchmarks(benchmark_id) ON DELETE CASCADE,
    name           VARCHAR(80) NOT NULL,
    description    TEXT,
    weight         NUMERIC(4,3) NOT NULL CHECK (weight > 0 AND weight <= 1),
    min_score      NUMERIC(5,2) NOT NULL DEFAULT 0,
    max_score      NUMERIC(5,2) NOT NULL DEFAULT 10,
    scoring_method VARCHAR(10) NOT NULL DEFAULT 'auto'
                   CHECK (scoring_method IN ('auto', 'human', 'hybrid')),
    CONSTRAINT uq_criterion_name UNIQUE (benchmark_id, name),
    CONSTRAINT ck_score_scale CHECK (max_score > min_score)
);

-- ---------------------------------------------------------------------
-- 9. BENCHMARK_RUNS : one execution of a benchmark
-- ---------------------------------------------------------------------
CREATE TABLE benchmark_runs (
    run_id       INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    benchmark_id INT NOT NULL REFERENCES benchmarks(benchmark_id) ON DELETE CASCADE,
    triggered_by INT NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
    status       VARCHAR(20) NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at  TIMESTAMPTZ,
    notes        TEXT,
    CONSTRAINT ck_run_time_order CHECK (finished_at IS NULL OR finished_at >= started_at),
    CONSTRAINT ck_finished_has_time CHECK (status NOT IN ('completed', 'failed') OR finished_at IS NOT NULL)
);

-- ---------------------------------------------------------------------
-- 10. AGENT_RUN_RESULTS : one agent version x one test case x one attempt
-- ---------------------------------------------------------------------
CREATE TABLE agent_run_results (
    result_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id             INT NOT NULL REFERENCES benchmark_runs(run_id) ON DELETE CASCADE,
    version_id         INT NOT NULL REFERENCES agent_versions(version_id) ON DELETE RESTRICT,
    test_case_id       INT NOT NULL REFERENCES test_cases(test_case_id) ON DELETE CASCADE,
    attempt_no         SMALLINT NOT NULL DEFAULT 1 CHECK (attempt_no >= 1),
    status             VARCHAR(10) NOT NULL
                       CHECK (status IN ('success', 'failed', 'timeout', 'error')),
    output_text        TEXT,
    output_ref         VARCHAR(255),
    latency_ms         INT NOT NULL CHECK (latency_ms >= 0),
    input_tokens       INT NOT NULL DEFAULT 0 CHECK (input_tokens  >= 0),
    output_tokens      INT NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    estimated_cost_usd NUMERIC(10,6) NOT NULL DEFAULT 0 CHECK (estimated_cost_usd >= 0),
    error_message      TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_result UNIQUE (run_id, version_id, test_case_id, attempt_no),
    -- a non-successful result must explain why
    CONSTRAINT ck_error_explained CHECK (status = 'success' OR error_message IS NOT NULL)
);

-- ---------------------------------------------------------------------
-- 11. QUALITY_SCORES : score of one result against one criterion
-- ---------------------------------------------------------------------
CREATE TABLE quality_scores (
    score_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    result_id     BIGINT NOT NULL REFERENCES agent_run_results(result_id) ON DELETE CASCADE,
    criterion_id  INT    NOT NULL REFERENCES evaluation_criteria(criterion_id) ON DELETE CASCADE,
    score         NUMERIC(5,2) NOT NULL,
    scored_by     VARCHAR(10) NOT NULL DEFAULT 'auto' CHECK (scored_by IN ('auto', 'human')),
    scorer_user_id INT REFERENCES users(user_id) ON DELETE SET NULL,
    comment       TEXT,
    scored_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_score UNIQUE (result_id, criterion_id),
    CONSTRAINT ck_human_has_scorer CHECK (scored_by <> 'human' OR scorer_user_id IS NOT NULL)
);

-- ---------------------------------------------------------------------
-- 12. COMPARISONS : a recommendation produced for a run + user priorities
-- ---------------------------------------------------------------------
CREATE TABLE comparisons (
    comparison_id          INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id                 INT NOT NULL REFERENCES benchmark_runs(run_id) ON DELETE CASCADE,
    requested_by           INT NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
    weight_quality         NUMERIC(4,3) NOT NULL CHECK (weight_quality BETWEEN 0 AND 1),
    weight_cost            NUMERIC(4,3) NOT NULL CHECK (weight_cost    BETWEEN 0 AND 1),
    weight_latency         NUMERIC(4,3) NOT NULL CHECK (weight_latency BETWEEN 0 AND 1),
    weight_success         NUMERIC(4,3) NOT NULL CHECK (weight_success BETWEEN 0 AND 1),
    recommended_version_id INT REFERENCES agent_versions(version_id) ON DELETE SET NULL,
    explanation            TEXT NOT NULL,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_weights_sum_to_one CHECK (
        abs(weight_quality + weight_cost + weight_latency + weight_success - 1) < 0.01)
);

-- ---------------------------------------------------------------------
-- 12b. COMPARISON_RANKINGS : one ranked row per agent version
--      (added for 1NF: a comparison ranks many agents)
-- ---------------------------------------------------------------------
CREATE TABLE comparison_rankings (
    comparison_id  INT NOT NULL REFERENCES comparisons(comparison_id) ON DELETE CASCADE,
    version_id     INT NOT NULL REFERENCES agent_versions(version_id) ON DELETE RESTRICT,
    rank_position  SMALLINT NOT NULL CHECK (rank_position >= 1),
    weighted_score NUMERIC(6,4) NOT NULL CHECK (weighted_score BETWEEN 0 AND 1),
    avg_quality    NUMERIC(5,2),
    avg_cost_usd   NUMERIC(10,6),
    avg_latency_ms NUMERIC(10,1),
    success_rate   NUMERIC(5,4) CHECK (success_rate BETWEEN 0 AND 1),
    PRIMARY KEY (comparison_id, version_id),
    CONSTRAINT uq_rank UNIQUE (comparison_id, rank_position)
);

-- ---------------------------------------------------------------------
-- Indexes on foreign keys and frequent filters
-- ---------------------------------------------------------------------
CREATE INDEX ix_projects_owner          ON projects(owner_id);
CREATE INDEX ix_agents_task             ON agents(task_id);
CREATE INDEX ix_versions_agent          ON agent_versions(agent_id);
CREATE INDEX ix_benchmarks_project      ON benchmarks(project_id);
CREATE INDEX ix_participants_version    ON benchmark_participants(version_id);
CREATE INDEX ix_runs_benchmark          ON benchmark_runs(benchmark_id, started_at DESC);
CREATE INDEX ix_results_run_version     ON agent_run_results(run_id, version_id);
CREATE INDEX ix_results_status          ON agent_run_results(status) WHERE status <> 'success';
CREATE INDEX ix_scores_criterion        ON quality_scores(criterion_id);
CREATE INDEX ix_comparisons_run         ON comparisons(run_id);
