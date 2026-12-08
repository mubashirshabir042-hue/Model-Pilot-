# ModelPilot — Implementation Plan (APPROVED 2026-12-08)

Decisions: 14 tables (both normalization tables added) · React + Vite dashboard · simulated agents + optional
live Claude adapter · PostgreSQL installed manually by the team (winget download returned 403).

Source documents: *ModelPilot_DBMS_Project_Proposal.pdf* (concept) and
*CSC204_Database_Systems_Project_Proposal.pdf* (submitted proposal — Saad Sajjad, Mubashir, Joun).

## 1. What the course must see (from proposal §7 / §4 "Expected Outcomes")

| Requirement | Where it will live |
|---|---|
| ER diagram with relationships + cardinalities | `docs/ERD.md` (Mermaid) + exported PNG |
| PK, FK, UNIQUE, CHECK, normalization (3NF) | `database/01_schema.sql`, `docs/NORMALIZATION.md` |
| JOIN, GROUP BY, aggregates, subqueries, views | `database/03_views.sql`, `database/05_reports.sql` |
| Transaction recording a run + results atomically | `database/04_procedures.sql` (`record_agent_result` / `finalize_run`) + used by backend |
| Reports: avg quality, cost, latency, success rate by agent | SQL views → API → dashboard charts |
| Dashboard explaining the recommendation | Web UI "Compare" page with priority sliders |

## 2. Analysis of the proposed 12 tables

The 12 tables are sound. Two gaps would break normalization / correctness:

1. **Which agent versions take part in a benchmark?** No table records this (M:N between
   Benchmarks and AgentVersions). → add junction table **BenchmarkParticipants**.
2. **Comparisons holds rankings for several agents** — storing "rank 1 = A, rank 2 = B" in one row
   violates 1NF. → keep **Comparisons** (header: run, user priorities, winner, explanation) and add
   **ComparisonRankings** (one row per agent version with its weighted score and rank).

Result: 12 proposed tables + 2 supporting tables = 14 tables. All proposal names are kept.

Key relationships: Users 1—N Projects; Projects 1—N Benchmarks; Tasks 1—N Agents, Tasks 1—N Benchmarks;
Agents 1—N AgentVersions; Benchmarks 1—N TestCases, 1—N EvaluationCriteria, 1—N BenchmarkRuns;
BenchmarkRuns 1—N AgentRunResults (UNIQUE run+version+test case); AgentRunResults 1—N QualityScores
(UNIQUE result+criterion); BenchmarkRuns 1—N Comparisons 1—N ComparisonRankings.

## 3. Build order

1. **Database** — schema, constraints, indexes, triggers, views, stored procedures, seed data
   (cold-email task, 3 agents, ~10 test cases, recorded results), report queries.
2. **Evaluation engine** (Python) — agent adapters (simulated/recorded agents by default, optional live
   LLM adapter), run executor using a DB transaction, scoring + weighted recommendation with explanation.
3. **Backend** — FastAPI with raw SQL via psycopg (keeps SQL visible for the DBMS grade), Pydantic
   validation, endpoints for CRUD, run, compare, reports.
4. **Frontend** — dashboard: overview KPIs, agents, benchmarks, run history, comparison with
   priority sliders + charts + "why this agent" explanation.
5. **Docs & demo** — ERD, normalization notes, SQL showcase, setup README, demo script; tests.

## 4. Team mapping (proposal §5)
- Saad / Student 1 — Database: step 1
- Mubashir / Student 2 — Evaluation logic: step 2
- Joun / Student 3 — Backend & UI: steps 3–4

## 5. New steps needing approval
- Install PostgreSQL (not on this machine).
- Add 2 tables (BenchmarkParticipants, ComparisonRankings).
- Frontend technology choice.
- Simulated agents first vs. live LLM API calls.
- `git init` the project folder.
