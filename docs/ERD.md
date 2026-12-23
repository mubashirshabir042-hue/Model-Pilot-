# ModelPilot — Entity Relationship Diagram

14 tables in schema `modelpilot`: the 12 tables from the proposal plus 2 that normalization requires
(`benchmark_participants`, `comparison_rankings`). Renders on GitHub, VS Code (Markdown Preview Mermaid),
or https://mermaid.live (paste the block to export PNG/SVG for the report).

```mermaid
erDiagram
    USERS ||--o{ PROJECTS : owns
    USERS ||--o{ AGENTS : registers
    USERS ||--o{ BENCHMARK_RUNS : triggers
    USERS ||--o{ COMPARISONS : requests
    USERS |o--o{ QUALITY_SCORES : "reviews (human)"

    TASKS |o--o{ AGENTS : "category of"
    TASKS ||--o{ BENCHMARKS : "category of"

    PROJECTS ||--o{ BENCHMARKS : contains

    AGENTS ||--|{ AGENT_VERSIONS : "has versions"

    BENCHMARKS ||--o{ BENCHMARK_PARTICIPANTS : includes
    AGENT_VERSIONS ||--o{ BENCHMARK_PARTICIPANTS : "joins"

    BENCHMARKS ||--o{ TEST_CASES : defines
    BENCHMARKS ||--o{ EVALUATION_CRITERIA : "scored by"
    BENCHMARKS ||--o{ BENCHMARK_RUNS : "executed as"

    BENCHMARK_RUNS ||--o{ AGENT_RUN_RESULTS : produces
    AGENT_VERSIONS ||--o{ AGENT_RUN_RESULTS : "answers in"
    TEST_CASES ||--o{ AGENT_RUN_RESULTS : "answered in"

    AGENT_RUN_RESULTS ||--o{ QUALITY_SCORES : "scored in"
    EVALUATION_CRITERIA ||--o{ QUALITY_SCORES : "applied in"

    BENCHMARK_RUNS ||--o{ COMPARISONS : "compared in"
    AGENT_VERSIONS |o--o{ COMPARISONS : "recommended in"
    COMPARISONS ||--|{ COMPARISON_RANKINGS : ranks
    AGENT_VERSIONS ||--o{ COMPARISON_RANKINGS : "ranked in"

    USERS {
        int user_id PK
        varchar full_name
        varchar email UK
        varchar role "admin|evaluator|viewer"
        timestamptz created_at
    }
    PROJECTS {
        int project_id PK
        int owner_id FK
        varchar name "UK(owner_id,name)"
        text description
    }
    TASKS {
        int task_id PK
        varchar name UK
        varchar output_type
    }
    AGENTS {
        int agent_id PK
        int task_id FK "NULL = any task"
        int created_by FK
        varchar name "UK(task_id,name)"
        varchar provider
    }
    AGENT_VERSIONS {
        int version_id PK
        int agent_id FK
        varchar version_label "UK(agent_id,label)"
        varchar adapter_type "simulated|recorded|http|llm"
        varchar endpoint_url
        varchar model_name
        jsonb config
        numeric cost_per_1k_input_tokens
        numeric cost_per_1k_output_tokens
        bool is_active
    }
    BENCHMARKS {
        int benchmark_id PK
        int project_id FK
        int task_id FK
        varchar name "UK(project_id,name)"
        smallint repetitions "1..10"
        int timeout_seconds
        varchar status "draft|active|archived"
    }
    BENCHMARK_PARTICIPANTS {
        int benchmark_id PK, FK
        int version_id PK, FK
        timestamptz added_at
    }
    TEST_CASES {
        int test_case_id PK
        int benchmark_id FK
        smallint case_number "UK(benchmark_id,case_number)"
        varchar title
        jsonb input_payload
        varchar difficulty
    }
    EVALUATION_CRITERIA {
        int criterion_id PK
        int benchmark_id FK
        varchar name "UK(benchmark_id,name)"
        numeric weight "0<w<=1"
        numeric min_score
        numeric max_score "max>min"
        varchar scoring_method
    }
    BENCHMARK_RUNS {
        int run_id PK
        int benchmark_id FK
        int triggered_by FK
        varchar status
        timestamptz started_at
        timestamptz finished_at ">= started_at"
    }
    AGENT_RUN_RESULTS {
        bigint result_id PK
        int run_id FK
        int version_id FK
        int test_case_id FK
        smallint attempt_no "UK(run,version,case,attempt)"
        varchar status
        text output_text
        int latency_ms
        int input_tokens
        int output_tokens
        numeric estimated_cost_usd
        text error_message
    }
    QUALITY_SCORES {
        bigint score_id PK
        bigint result_id FK
        int criterion_id FK "UK(result_id,criterion_id)"
        numeric score
        varchar scored_by
        int scorer_user_id FK
    }
    COMPARISONS {
        int comparison_id PK
        int run_id FK
        int requested_by FK
        numeric weight_quality "sum of 4 weights = 1"
        numeric weight_cost
        numeric weight_latency
        numeric weight_success
        int recommended_version_id FK
        text explanation
    }
    COMPARISON_RANKINGS {
        int comparison_id PK, FK
        int version_id PK, FK
        smallint rank_position "UK(comparison_id,rank)"
        numeric weighted_score
        numeric avg_quality
        numeric avg_cost_usd
        numeric avg_latency_ms
        numeric success_rate
    }
```

## Cardinalities in words

| Relationship | Cardinality | Enforced by |
|---|---|---|
| User owns Projects | 1 : N | `projects.owner_id` FK |
| Task categorizes Agents / Benchmarks | 1 : N | FKs `agents.task_id` (optional: NULL = general-purpose agent that may join any task's benchmark), `benchmarks.task_id` |
| Agent has Versions | 1 : N (at least 1 in practice) | `agent_versions.agent_id` FK, ON DELETE CASCADE |
| Benchmark ↔ Agent Version | M : N | junction `benchmark_participants` (composite PK) + trigger: same task only (general-purpose agents may join any) |
| Benchmark has Test Cases / Criteria / Runs | 1 : N | FKs, ON DELETE CASCADE |
| Run × Version × Test case × Attempt → Result | exactly one | `UNIQUE (run_id, version_id, test_case_id, attempt_no)` |
| Result × Criterion → Score | at most one | `UNIQUE (result_id, criterion_id)` |
| Run has Comparisons | 1 : N (one per priority set) | `comparisons.run_id` FK |
| Comparison ranks Versions | 1 : N | `comparison_rankings` (composite PK), `UNIQUE (comparison_id, rank_position)` |
