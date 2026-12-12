# 10-minute presentation script

| Min | Who | Show |
|---|---|---|
| 0–1 | Saad | Problem: choosing between AI agents. Same input, measured trade-offs, and no single agent wins for every priority. |
| 1–3 | Saad | `docs/ERD.md`: the 14 tables and why 2 were added (`docs/NORMALIZATION.md` §1). Open `01_schema.sql` and point out CHECK/UNIQUE/FK examples. |
| 3–4 | Saad | In psql run `\i database/07_transaction_demo.sql`: a COMMIT, then a rollback caused by an invalid score, then constraint errors. |
| 4–6 | Mubashir | Adapters (same prompt for all), the scorer rules, and the recommender formula. Run `pytest -q`. |
| 6–9 | Joun | Dashboard: Benchmarks → **Run benchmark** → run page. Move sliders from *quality first* to *budget* and watch the winner change. Open an output and do a human score override. Then open the summarization or support benchmark: same tables, different task. |
| 9–10 | Joun | SQL Reports page: leaderboard, `HAVING` + subquery, `LAG` window, `NOT EXISTS`. Switch to *Demo Viewer* to show the role check (403). |

Likely questions:
- *Why JSONB for test inputs?* Different task categories need different input shapes (prospect, document, support ticket). The JSONB value is one atomic input document (see NORMALIZATION §2).
- *How do you add a new kind of agent?* Insert a row in `tasks` (or use the Task categories form). No schema change; the generic kit scores it.
- *Why store averages in comparison_rankings?* It's a historical snapshot (NORMALIZATION §3).
- *Are scores objective?* They are rule-based and transparent, and a human reviewer can override them.
