-- =====================================================================
-- ModelPilot — 06_reports.sql
-- Course showcase queries. The backend loads this file and exposes each
-- block on the dashboard's "SQL Reports" page, so the SQL shown there is
-- exactly the SQL that runs.  Block format:
--   -- @report <key> | <title> | <concepts>
-- =====================================================================

-- @report leaderboard | Overall agent leaderboard | VIEW, JOIN, GROUP BY, AVG
SELECT display_name, runs, results, avg_quality, avg_cost_usd, avg_latency_ms,
       ROUND(success_rate * 100, 1) AS success_pct
FROM modelpilot.v_agent_overall_performance
ORDER BY avg_quality DESC;

-- @report latest_run | Metrics of the latest completed run | Subquery, window functions (RANK)
SELECT display_name, avg_quality, avg_cost_usd, avg_latency_ms, success_rate,
       rank_quality, rank_cost, rank_latency
FROM modelpilot.v_run_normalized_metrics
WHERE run_id = (SELECT MAX(run_id) FROM modelpilot.benchmark_runs WHERE status = 'completed')
ORDER BY rank_quality;

-- @report above_average | Agents whose quality beats the overall average | HAVING + scalar subquery
SELECT c.display_name,
       ROUND(AVG(q.quality_score), 2) AS avg_quality
FROM modelpilot.v_result_quality q
JOIN modelpilot.v_agent_catalog c ON c.version_id = q.version_id
GROUP BY c.display_name
HAVING AVG(q.quality_score) > (SELECT AVG(quality_score) FROM modelpilot.v_result_quality)
ORDER BY avg_quality DESC;

-- @report cost_efficiency | Quality points per US cent | Arithmetic on aggregates, NULLIF
SELECT display_name,
       avg_quality,
       ROUND(avg_cost_usd * 100, 4) AS avg_cost_cents,
       ROUND(avg_quality / NULLIF(avg_cost_usd * 100, 0), 2) AS quality_per_cent
FROM modelpilot.v_agent_overall_performance
ORDER BY quality_per_cent DESC NULLS LAST;

-- @report failures | Failure analysis by agent and status | JOIN, GROUP BY, STRING_AGG
SELECT c.display_name,
       r.status,
       COUNT(*) AS occurrences,
       STRING_AGG(DISTINCT r.error_message, ' / ') AS messages
FROM modelpilot.agent_run_results r
JOIN modelpilot.v_agent_catalog c ON c.version_id = r.version_id
WHERE r.status <> 'success'
GROUP BY c.display_name, r.status
ORDER BY occurrences DESC;

-- @report hardest_cases | Hardest test cases (lowest average quality) | 3-table JOIN, GROUP BY
SELECT tc.case_number, tc.title, tc.difficulty,
       ROUND(AVG(COALESCE(q.quality_score, 0)), 2) AS avg_quality,
       COUNT(*) FILTER (WHERE r.status <> 'success') AS failures
FROM modelpilot.test_cases tc
JOIN modelpilot.agent_run_results r ON r.test_case_id = tc.test_case_id
LEFT JOIN modelpilot.v_result_quality q ON q.result_id = r.result_id
GROUP BY tc.test_case_id, tc.case_number, tc.title, tc.difficulty
ORDER BY avg_quality ASC;

-- @report criterion_matrix | Criterion strengths per agent (pivot) | Conditional aggregation (FILTER)
SELECT c.display_name,
       ROUND(AVG(qs.score) FILTER (WHERE ec.name = 'Personalization'),  2) AS personalization,
       ROUND(AVG(qs.score) FILTER (WHERE ec.name = 'Clarity'),          2) AS clarity,
       ROUND(AVG(qs.score) FILTER (WHERE ec.name = 'Call to Action'),   2) AS call_to_action,
       ROUND(AVG(qs.score) FILTER (WHERE ec.name = 'Professional Tone'),2) AS tone,
       ROUND(AVG(qs.score) FILTER (WHERE ec.name = 'Conciseness'),      2) AS conciseness
FROM modelpilot.quality_scores qs
JOIN modelpilot.evaluation_criteria ec ON ec.criterion_id = qs.criterion_id
JOIN modelpilot.agent_run_results r    ON r.result_id     = qs.result_id
JOIN modelpilot.v_agent_catalog c      ON c.version_id    = r.version_id
GROUP BY c.display_name
ORDER BY c.display_name;

-- @report never_failed | Agent versions that never failed a test | NOT EXISTS (correlated subquery)
SELECT c.display_name, c.provider
FROM modelpilot.v_agent_catalog c
WHERE EXISTS     (SELECT 1 FROM modelpilot.agent_run_results r WHERE r.version_id = c.version_id)
  AND NOT EXISTS (SELECT 1 FROM modelpilot.agent_run_results r
                  WHERE r.version_id = c.version_id AND r.status <> 'success');

-- @report version_progress | Improvement between versions of the same agent | Window function LAG
SELECT agent_name, version_label, avg_quality, avg_latency_ms,
       avg_quality - LAG(avg_quality) OVER (PARTITION BY agent_name ORDER BY version_label) AS quality_change,
       avg_latency_ms - LAG(avg_latency_ms) OVER (PARTITION BY agent_name ORDER BY version_label) AS latency_change_ms
FROM (
    SELECT c.agent_name, c.version_label, p.avg_quality, p.avg_latency_ms
    FROM modelpilot.v_agent_overall_performance p
    JOIN modelpilot.v_agent_catalog c ON c.version_id = p.version_id
) per_version
ORDER BY agent_name, version_label;

-- @report run_costs | Cost per run with running total | SUM() OVER (ORDER BY)
SELECT run_id, benchmark_name, triggered_by, status, result_count, total_cost_usd,
       SUM(total_cost_usd) OVER (ORDER BY run_id) AS cumulative_cost_usd
FROM modelpilot.v_run_history
ORDER BY run_id;

-- @report recommendations | Recommendation history | VIEW over 4 JOINs
SELECT comparison_id, run_id, requested_by, recommended_agent, winner_score,
       weight_quality, weight_cost, weight_latency, weight_success, created_at
FROM modelpilot.v_comparison_summary
ORDER BY created_at DESC;

-- @report coverage | Agents not yet in any benchmark | LEFT JOIN ... IS NULL
SELECT c.display_name, c.task_name, c.adapter_type, c.is_active
FROM modelpilot.v_agent_catalog c
LEFT JOIN modelpilot.benchmark_participants bp ON bp.version_id = c.version_id
WHERE bp.version_id IS NULL;
