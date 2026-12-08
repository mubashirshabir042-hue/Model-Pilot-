-- =====================================================================
-- ModelPilot — 05_seed.sql
-- Demo data: cold-email benchmark with 4 agent versions and 8 prospects.
-- Benchmark RUNS are produced by the Python engine (scripts/seed_runs.py)
-- so that every stored result is a real, reproducible execution.
-- =====================================================================
SET search_path TO modelpilot, public;

-- Users -----------------------------------------------------------------
INSERT INTO users (full_name, email, role) VALUES
 ('Saad Sajjad', 'saad@modelpilot.local',     'admin'),
 ('Mubashir',    'mubashir@modelpilot.local', 'evaluator'),
 ('Joun',        'joun@modelpilot.local',     'evaluator'),
 ('Demo Viewer', 'viewer@modelpilot.local',   'viewer');

-- Tasks -----------------------------------------------------------------
INSERT INTO tasks (name, description, output_type) VALUES
 ('Cold Email Generation', 'Write a short, personalized B2B cold email for a given prospect.', 'text'),
 ('Text Summarization',    'Summarize a document into a few key sentences.',                    'text'),
 ('Support Reply',         'Draft a polite customer-support reply to a ticket.',                'text');

-- Project ---------------------------------------------------------------
INSERT INTO projects (owner_id, name, description)
SELECT user_id, 'Outbound Sales Assistant', 'Choose the best cold-email agent for our SDR team.'
FROM users WHERE email = 'saad@modelpilot.local';

-- Agents (all fictional) -----------------------------------------------
INSERT INTO agents (task_id, created_by, name, provider, description)
SELECT t.task_id, u.user_id, v.name, v.provider, v.descr
FROM (VALUES
  ('Cold Email Generation', 'SwiftMail',     'Northwind Labs', 'Fast template-driven emailer; cheap but generic.'),
  ('Cold Email Generation', 'ProseCraft',    'Lumen AI',       'Research-heavy writer focused on personalization.'),
  ('Cold Email Generation', 'PipelineForge', 'Forge Systems',  'Budget agent with aggressive sales tone.'),
  ('Cold Email Generation', 'LiveLLM Mailer','Anthropic API',  'Real LLM agent; needs ANTHROPIC_API_KEY.'),
  ('Text Summarization',    'BriefBot',      'Northwind Labs', 'Extractive summarizer (not benchmarked yet).')
) AS v(task, name, provider, descr)
JOIN tasks t ON t.name = v.task
JOIN users u ON u.email = 'mubashir@modelpilot.local';

-- Agent versions --------------------------------------------------------
-- config.profile drives the simulated adapter (see backend/app/engine/adapters.py)
INSERT INTO agent_versions (agent_id, version_label, adapter_type, model_name, config,
                            cost_per_1k_input_tokens, cost_per_1k_output_tokens, is_active, released_at)
SELECT a.agent_id, v.label, v.adapter, v.model, v.cfg::jsonb, v.cin, v.cout, v.active, v.released::date
FROM (VALUES
 ('SwiftMail',     'v1.0', 'simulated', NULL,
   '{"profile":{"personalization":0.35,"structure":0.75,"cta":0.70,"tone":0.80,"brevity":0.90,"latency_ms":[700,1300],"failure_rate":0.04,"style":"template"}}',
   0.0020, 0.0040, TRUE, '2026-03-01'),
 ('ProseCraft',    'v1.0', 'simulated', NULL,
   '{"profile":{"personalization":0.80,"structure":0.70,"cta":0.65,"tone":0.85,"brevity":0.45,"latency_ms":[3500,6000],"failure_rate":0.06,"style":"research"}}',
   0.0080, 0.0160, TRUE, '2026-02-10'),
 ('ProseCraft',    'v2.0', 'simulated', NULL,
   '{"profile":{"personalization":0.90,"structure":0.85,"cta":0.85,"tone":0.90,"brevity":0.70,"latency_ms":[2200,3800],"failure_rate":0.02,"style":"research"}}',
   0.0060, 0.0120, TRUE, '2026-09-15'),
 ('PipelineForge', 'v1.0', 'simulated', NULL,
   '{"profile":{"personalization":0.45,"structure":0.55,"cta":0.90,"tone":0.35,"brevity":0.75,"latency_ms":[900,2200],"failure_rate":0.15,"style":"pushy"}}',
   0.0010, 0.0020, TRUE, '2026-05-20'),
 ('LiveLLM Mailer','v1.0', 'llm', 'claude-opus-5-5',
   '{"max_tokens":2000,"effort":"low"}',
   0.0040, 0.0200, FALSE, '2026-12-01'),
 ('BriefBot',      'v0.9', 'simulated', NULL,
   '{"profile":{"personalization":0.5,"structure":0.7,"cta":0.5,"tone":0.8,"brevity":0.9,"latency_ms":[400,900],"failure_rate":0.02,"style":"template"}}',
   0.0010, 0.0010, TRUE, '2026-06-01')
) AS v(agent, label, adapter, model, cfg, cin, cout, active, released)
JOIN agents a ON a.name = v.agent;

-- Benchmarks ------------------------------------------------------------
INSERT INTO benchmarks (project_id, task_id, name, goal, repetitions, timeout_seconds, status)
SELECT p.project_id, t.task_id, v.name, v.goal, v.reps, v.timeout, v.status
FROM (VALUES
 ('Cold Email - SaaS Prospects',
  'Find the agent that writes the most personalized, clear cold emails at a reasonable cost for SaaS decision makers.',
  1, 30, 'active'),
 ('Cold Email - Enterprise (draft)',
  'Future benchmark for enterprise procurement contacts.', 1, 60, 'draft')
) AS v(name, goal, reps, timeout, status)
JOIN projects p ON p.name = 'Outbound Sales Assistant'
JOIN tasks    t ON t.name = 'Cold Email Generation';

-- Participants (4 simulated versions; LiveLLM is added when a key exists)
INSERT INTO benchmark_participants (benchmark_id, version_id)
SELECT b.benchmark_id, c.version_id
FROM benchmarks b
JOIN v_agent_catalog c ON c.display_name IN ('SwiftMail v1.0', 'ProseCraft v1.0', 'ProseCraft v2.0', 'PipelineForge v1.0')
WHERE b.name = 'Cold Email - SaaS Prospects';

-- Evaluation criteria (weights sum to 1.0) ------------------------------
INSERT INTO evaluation_criteria (benchmark_id, name, description, weight, min_score, max_score, scoring_method)
SELECT b.benchmark_id, v.name, v.descr, v.w, 0, 10, 'auto'
FROM (VALUES
 ('Personalization', 'Mentions the prospect, company and their specific pain point.', 0.30),
 ('Clarity',         'Readable sentences and a clear value proposition.',              0.20),
 ('Call to Action',  'Ends with one specific, low-friction next step.',                0.20),
 ('Professional Tone','Polite, no spam words, no excessive punctuation or caps.',      0.15),
 ('Conciseness',     'Body between 60 and 150 words.',                                  0.15)
) AS v(name, descr, w)
CROSS JOIN benchmarks b
WHERE b.name = 'Cold Email - SaaS Prospects';

-- Test cases (fictional prospects) ------------------------------------
INSERT INTO test_cases (benchmark_id, case_number, title, input_payload, expected_notes, difficulty)
SELECT b.benchmark_id, v.n, v.title, v.payload::jsonb, v.notes, v.diff
FROM (VALUES
 (1, 'Fintech CFO - slow month-end close',
  '{"prospect_name":"Amna Khalid","title":"CFO","company":"LedgerLoop","industry":"Fintech","company_size":120,"pain_point":"month-end close takes 9 days","product":"CloseFast automated reconciliation","sender_name":"Saad","goal":"book a 15-minute demo"}',
  'Should mention the 9-day close and offer a short demo.', 'easy'),
 (2, 'E-commerce Head of Growth - cart abandonment',
  '{"prospect_name":"Daniel Price","title":"Head of Growth","company":"Cartwheel","industry":"E-commerce","company_size":60,"pain_point":"cart abandonment above 70%","product":"RecoverIQ checkout nudges","sender_name":"Saad","goal":"book a 15-minute demo"}',
  'Reference the abandonment rate with a concrete benefit.', 'easy'),
 (3, 'Healthcare IT Director - compliance audits',
  '{"prospect_name":"Sara Imtiaz","title":"IT Director","company":"MediNova Clinics","industry":"Healthcare","company_size":800,"pain_point":"manual HIPAA audit preparation","product":"AuditTrail compliance automation","sender_name":"Mubashir","goal":"share a case study"}',
  'Must stay formal; regulated industry.', 'hard'),
 (4, 'Logistics VP Ops - route delays',
  '{"prospect_name":"Omar Farooq","title":"VP Operations","company":"SwiftHaul","industry":"Logistics","company_size":350,"pain_point":"late deliveries from poor route planning","product":"RouteMind optimization","sender_name":"Mubashir","goal":"book a 15-minute demo"}',
  NULL, 'medium'),
 (5, 'EdTech Founder - student churn',
  '{"prospect_name":"Hina Raza","title":"Founder","company":"LearnLoop","industry":"EdTech","company_size":25,"pain_point":"students drop courses after week two","product":"EngageAI nudges","sender_name":"Joun","goal":"start a free pilot"}',
  'Founder at small company: short and direct.', 'medium'),
 (6, 'Manufacturing Plant Manager - downtime',
  '{"prospect_name":"Kevin Brooks","title":"Plant Manager","company":"Ironclad Parts","industry":"Manufacturing","company_size":1500,"pain_point":"unplanned machine downtime","product":"SenseGrid predictive maintenance","sender_name":"Joun","goal":"book a site visit"}',
  NULL, 'hard'),
 (7, 'SaaS CTO - cloud costs',
  '{"prospect_name":"Fatima Noor","title":"CTO","company":"Stackly","industry":"SaaS","company_size":90,"pain_point":"cloud bill grew 40% this year","product":"CloudTrim cost optimizer","sender_name":"Saad","goal":"book a 15-minute demo"}',
  'Technical audience; avoid fluff.', 'medium'),
 (8, 'Retail Marketing Lead - low email open rates',
  '{"prospect_name":"Lucas Meyer","title":"Marketing Lead","company":"UrbanThread","industry":"Retail","company_size":200,"pain_point":"newsletter open rate under 12%","product":"InboxLift subject-line testing","sender_name":"Joun","goal":"share a case study"}',
  NULL, 'easy')
) AS v(n, title, payload, notes, diff)
CROSS JOIN benchmarks b
WHERE b.name = 'Cold Email - SaaS Prospects';

-- Draft benchmark gets one criterion only (shows validation failing) -----
INSERT INTO evaluation_criteria (benchmark_id, name, weight)
SELECT benchmark_id, 'Overall Quality', 0.5 FROM benchmarks WHERE name = 'Cold Email - Enterprise (draft)';
