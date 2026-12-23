-- =====================================================================
-- ModelPilot — 03_views.sql
-- Reporting views: JOIN, GROUP BY, aggregates, subqueries, window functions
-- =====================================================================
SET search_path TO modelpilot, public;

-- ---------------------------------------------------------------------
-- V1. Readable agent catalogue (agent + version + task)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_agent_catalog AS
SELECT av.version_id,
       a.agent_id,
       a.name                          AS agent_name,
       a.provider,
       av.version_label,
       a.name || ' ' || av.version_label AS display_name,
       a.task_id,                                   -- NULL = general-purpose
       COALESCE(t.name, 'Any task')::VARCHAR(100) AS task_name,
       av.adapter_type,
       av.model_name,
       av.cost_per_1k_input_tokens,
       av.cost_per_1k_output_tokens,
       av.is_active,
       av.released_at
FROM agent_versions av
JOIN agents a ON a.agent_id = av.agent_id
LEFT JOIN tasks t ON t.task_id = a.task_id;

-- ---------------------------------------------------------------------
-- V2. Weighted quality of every result on a 0–10 scale.
--     Each criterion score is rescaled to 0–1 using its own min/max,
--     then weighted:  SUM(w * normalized) / SUM(w) * 10
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_result_quality AS
SELECT r.result_id,
       r.run_id,
       r.version_id,
       r.test_case_id,
       r.status,
       ROUND(10 * SUM(ec.weight * (qs.score - ec.min_score) / (ec.max_score - ec.min_score))
                / NULLIF(SUM(ec.weight), 0), 2) AS quality_score,
       COUNT(qs.score_id)                       AS criteria_scored
FROM agent_run_results r
JOIN quality_scores      qs ON qs.result_id    = r.result_id
JOIN evaluation_criteria ec ON ec.criterion_id = qs.criterion_id
GROUP BY r.result_id, r.run_id, r.version_id, r.test_case_id, r.status;

-- ---------------------------------------------------------------------
-- V3. Per run, per agent version: the four headline metrics.
--     Failed results count as quality 0 so failure is never rewarded.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_run_agent_summary AS
SELECT br.run_id,
       br.benchmark_id,
       c.version_id,
       c.display_name,
       c.agent_name,
       c.version_label,
       COUNT(*)                                                        AS total_results,
       COUNT(*) FILTER (WHERE r.status = 'success')                    AS successes,
       COUNT(*) FILTER (WHERE r.status <> 'success')                   AS errors,
       ROUND(AVG(CASE WHEN r.status = 'success' THEN 1.0 ELSE 0 END), 4) AS success_rate,
       ROUND(AVG(COALESCE(q.quality_score, 0)), 2)                     AS avg_quality,
       ROUND(AVG(r.estimated_cost_usd), 6)                             AS avg_cost_usd,
       ROUND(SUM(r.estimated_cost_usd), 6)                             AS total_cost_usd,
       ROUND(AVG(r.latency_ms), 1)                                     AS avg_latency_ms,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY r.latency_ms)      AS p95_latency_ms,
       SUM(r.input_tokens + r.output_tokens)                           AS total_tokens
FROM benchmark_runs br
JOIN agent_run_results r ON r.run_id     = br.run_id
JOIN v_agent_catalog   c ON c.version_id = r.version_id
LEFT JOIN v_result_quality q ON q.result_id = r.result_id
GROUP BY br.run_id, br.benchmark_id, c.version_id, c.display_name, c.agent_name, c.version_label;

-- ---------------------------------------------------------------------
-- V4. Metrics normalized to 0–1 inside each run (window functions).
--     1 = best in the run.  Cost and latency: lower is better.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_run_normalized_metrics AS
SELECT s.*,
       ROUND(s.avg_quality / 10.0, 4) AS norm_quality,
       ROUND(CASE WHEN MAX(s.avg_cost_usd) OVER w = MIN(s.avg_cost_usd) OVER w THEN 1
                  ELSE (MAX(s.avg_cost_usd) OVER w - s.avg_cost_usd)
                       / (MAX(s.avg_cost_usd) OVER w - MIN(s.avg_cost_usd) OVER w) END, 4) AS norm_cost,
       ROUND(CASE WHEN MAX(s.avg_latency_ms) OVER w = MIN(s.avg_latency_ms) OVER w THEN 1
                  ELSE (MAX(s.avg_latency_ms) OVER w - s.avg_latency_ms)
                       / (MAX(s.avg_latency_ms) OVER w - MIN(s.avg_latency_ms) OVER w) END, 4) AS norm_latency,
       s.success_rate                                     AS norm_success,
       RANK() OVER (PARTITION BY s.run_id ORDER BY s.avg_quality   DESC) AS rank_quality,
       RANK() OVER (PARTITION BY s.run_id ORDER BY s.avg_cost_usd   ASC) AS rank_cost,
       RANK() OVER (PARTITION BY s.run_id ORDER BY s.avg_latency_ms ASC) AS rank_latency,
       RANK() OVER (PARTITION BY s.run_id ORDER BY s.success_rate  DESC) AS rank_success
FROM v_run_agent_summary s
WINDOW w AS (PARTITION BY s.run_id);

-- ---------------------------------------------------------------------
-- V5. Average score per criterion, per run and agent version
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_criterion_breakdown AS
SELECT r.run_id,
       r.version_id,
       c.display_name,
       ec.criterion_id,
       ec.name   AS criterion_name,
       ec.weight,
       ROUND(AVG(qs.score), 2) AS avg_score,
       ec.max_score
FROM agent_run_results r
JOIN quality_scores      qs ON qs.result_id    = r.result_id
JOIN evaluation_criteria ec ON ec.criterion_id = qs.criterion_id
JOIN v_agent_catalog     c  ON c.version_id    = r.version_id
GROUP BY r.run_id, r.version_id, c.display_name, ec.criterion_id, ec.name, ec.weight, ec.max_score;

-- ---------------------------------------------------------------------
-- V6. Overall performance of each version across ALL completed runs
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_agent_overall_performance AS
SELECT c.version_id,
       c.display_name,
       c.task_name,
       COUNT(DISTINCT r.run_id)                                         AS runs,
       COUNT(r.result_id)                                               AS results,
       ROUND(AVG(COALESCE(q.quality_score, 0)), 2)                      AS avg_quality,
       ROUND(AVG(r.estimated_cost_usd), 6)                              AS avg_cost_usd,
       ROUND(AVG(r.latency_ms), 1)                                      AS avg_latency_ms,
       ROUND(AVG(CASE WHEN r.status = 'success' THEN 1.0 ELSE 0 END), 4) AS success_rate
FROM v_agent_catalog c
JOIN agent_run_results r  ON r.version_id = c.version_id
JOIN benchmark_runs    br ON br.run_id    = r.run_id AND br.status = 'completed'
LEFT JOIN v_result_quality q ON q.result_id = r.result_id
GROUP BY c.version_id, c.display_name, c.task_name;

-- ---------------------------------------------------------------------
-- V7. Benchmark overview with counts (correlated subqueries)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_benchmark_overview AS
SELECT b.benchmark_id,
       b.name,
       b.goal,
       b.status,
       b.repetitions,
       p.project_id,
       p.name AS project_name,
       t.name AS task_name,
       (SELECT COUNT(*) FROM test_cases tc            WHERE tc.benchmark_id = b.benchmark_id) AS test_case_count,
       (SELECT COUNT(*) FROM evaluation_criteria ec   WHERE ec.benchmark_id = b.benchmark_id) AS criteria_count,
       (SELECT COUNT(*) FROM benchmark_participants bp WHERE bp.benchmark_id = b.benchmark_id) AS participant_count,
       (SELECT COUNT(*) FROM benchmark_runs br        WHERE br.benchmark_id = b.benchmark_id) AS run_count,
       (SELECT MAX(br.started_at) FROM benchmark_runs br WHERE br.benchmark_id = b.benchmark_id) AS last_run_at,
       (SELECT ROUND(SUM(weight), 3) FROM evaluation_criteria ec WHERE ec.benchmark_id = b.benchmark_id) AS criteria_weight_total
FROM benchmarks b
JOIN projects p ON p.project_id = b.project_id
JOIN tasks    t ON t.task_id    = b.task_id;

-- ---------------------------------------------------------------------
-- V8. Run history with who ran it, duration and cost
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_run_history AS
SELECT br.run_id,
       br.benchmark_id,
       b.name                                           AS benchmark_name,
       u.full_name                                      AS triggered_by,
       br.status,
       br.started_at,
       br.finished_at,
       ROUND(EXTRACT(EPOCH FROM (br.finished_at - br.started_at))::numeric, 2) AS duration_seconds,
       COUNT(r.result_id)                               AS result_count,
       COUNT(r.result_id) FILTER (WHERE r.status <> 'success') AS error_count,
       ROUND(COALESCE(SUM(r.estimated_cost_usd), 0), 6) AS total_cost_usd,
       br.notes
FROM benchmark_runs br
JOIN benchmarks b ON b.benchmark_id = br.benchmark_id
JOIN users      u ON u.user_id      = br.triggered_by
LEFT JOIN agent_run_results r ON r.run_id = br.run_id
GROUP BY br.run_id, b.name, u.full_name;

-- ---------------------------------------------------------------------
-- V9. Comparisons with the winner's name
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_comparison_summary AS
SELECT cm.comparison_id,
       cm.run_id,
       br.benchmark_id,
       u.full_name AS requested_by,
       cm.weight_quality, cm.weight_cost, cm.weight_latency, cm.weight_success,
       cm.recommended_version_id,
       c.display_name AS recommended_agent,
       cr.weighted_score AS winner_score,
       cm.explanation,
       cm.created_at
FROM comparisons cm
JOIN benchmark_runs br ON br.run_id = cm.run_id
JOIN users u ON u.user_id = cm.requested_by
LEFT JOIN v_agent_catalog c ON c.version_id = cm.recommended_version_id
LEFT JOIN comparison_rankings cr
       ON cr.comparison_id = cm.comparison_id AND cr.version_id = cm.recommended_version_id;
