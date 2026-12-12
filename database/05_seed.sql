-- =====================================================================
-- ModelPilot — 05_seed.sql
-- Demo data: three task categories, each with its own benchmark and agents:
--   Cold Email Generation  (4 versions, 8 prospects)
--   Text Summarization     (4 versions, 6 documents x 2 repetitions)
--   Support Reply          (4 versions, 6 tickets x 2 repetitions)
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

-- Projects --------------------------------------------------------------
INSERT INTO projects (owner_id, name, description)
SELECT u.user_id, v.name, v.descr
FROM (VALUES
 ('saad@modelpilot.local',     'Outbound Sales Assistant', 'Choose the best cold-email agent for our SDR team.'),
 ('mubashir@modelpilot.local', 'Document Intelligence',    'Choose the summarizer for internal reports and memos.'),
 ('joun@modelpilot.local',     'Customer Support Desk',    'Choose the agent that drafts first replies to support tickets.')
) AS v(email, name, descr)
JOIN users u ON u.email = v.email;

-- Agents (all fictional) -----------------------------------------------
INSERT INTO agents (task_id, created_by, name, provider, description)
SELECT t.task_id, u.user_id, v.name, v.provider, v.descr
FROM (VALUES
  ('Cold Email Generation', 'SwiftMail',     'Northwind Labs', 'Fast template-driven emailer; cheap but generic.'),
  ('Cold Email Generation', 'ProseCraft',    'Lumen AI',       'Research-heavy writer focused on personalization.'),
  ('Cold Email Generation', 'PipelineForge', 'Forge Systems',  'Budget agent with aggressive sales tone.'),
  ('Cold Email Generation', 'LiveLLM Mailer','Anthropic API',  'Real LLM agent; needs ANTHROPIC_API_KEY.'),
  ('Cold Email Generation', 'Groq Mailer',   'Groq API',       'Real open model (OpenAI gpt-oss-120b) hosted on Groq; needs GROQ_API_KEY.'),
  ('Text Summarization',    'BriefBot',      'Northwind Labs', 'Fast extractive summarizer; short but misses points.'),
  ('Text Summarization',    'Condensa',      'Lumen AI',       'Thorough abstractive summarizer; slower and pricier.'),
  ('Text Summarization',    'TLDR Turbo',    'Forge Systems',  'Very cheap summarizer that sometimes invents facts.'),
  ('Text Summarization',    'LiveLLM Summarizer','Anthropic API','Real LLM agent; needs ANTHROPIC_API_KEY.'),
  ('Support Reply',         'HelpHero',      'Northwind Labs', 'Template replies; quick and polite but generic.'),
  ('Support Reply',         'CareDesk',      'Lumen AI',       'Empathetic, detailed replies that resolve the issue.'),
  ('Support Reply',         'TicketTamer',   'Forge Systems',  'Cheapest option; curt tone and frequent errors.'),
  ('Support Reply',         'LiveLLM Support','Anthropic API', 'Real LLM agent; needs ANTHROPIC_API_KEY.')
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
 -- Groq pricing for openai/gpt-oss-120b: $0.33 / $0.71 per million input / output tokens
 ('Groq Mailer',   'v1.0', 'llm', 'openai/gpt-oss-120b',
   '{"provider":"groq","max_completion_tokens":2000}',
   0.00033, 0.00071, FALSE, '2026-12-12'),
 -- Text summarization: traits coverage / faithfulness / brevity / clarity
 ('BriefBot',      'v0.9', 'simulated', NULL,
   '{"profile":{"coverage":0.55,"faithfulness":0.90,"brevity":0.95,"clarity":0.85,"latency_ms":[400,900],"failure_rate":0.02}}',
   0.0010, 0.0010, TRUE, '2026-06-01'),
 ('Condensa',      'v1.0', 'simulated', NULL,
   '{"profile":{"coverage":0.80,"faithfulness":0.88,"brevity":0.55,"clarity":0.75,"latency_ms":[3500,6000],"failure_rate":0.05}}',
   0.0090, 0.0180, TRUE, '2026-02-12'),
 ('Condensa',      'v2.0', 'simulated', NULL,
   '{"profile":{"coverage":0.93,"faithfulness":0.95,"brevity":0.85,"clarity":0.88,"latency_ms":[1800,3000],"failure_rate":0.02}}',
   0.0040, 0.0080, TRUE, '2026-09-01'),
 ('TLDR Turbo',    'v1.0', 'simulated', NULL,
   '{"profile":{"coverage":0.65,"faithfulness":0.40,"brevity":0.85,"clarity":0.60,"latency_ms":[300,700],"failure_rate":0.12}}',
   0.0005, 0.0008, TRUE, '2026-07-30'),
 ('LiveLLM Summarizer','v1.0', 'llm', 'claude-opus-5-5',
   '{"max_tokens":2000,"effort":"low"}',
   0.0040, 0.0200, FALSE, '2026-12-01'),
 -- Support reply: traits empathy / resolution / personalization / tone / brevity
 ('HelpHero',      'v1.0', 'simulated', NULL,
   '{"profile":{"empathy":0.75,"resolution":0.50,"personalization":0.45,"tone":0.90,"brevity":0.90,"latency_ms":[600,1200],"failure_rate":0.03}}',
   0.0015, 0.0030, TRUE, '2026-01-20'),
 ('CareDesk',      'v1.0', 'simulated', NULL,
   '{"profile":{"empathy":0.85,"resolution":0.80,"personalization":0.80,"tone":0.90,"brevity":0.50,"latency_ms":[3500,5500],"failure_rate":0.05}}',
   0.0090, 0.0180, TRUE, '2026-01-05'),
 ('CareDesk',      'v2.1', 'simulated', NULL,
   '{"profile":{"empathy":0.93,"resolution":0.92,"personalization":0.90,"tone":0.95,"brevity":0.80,"latency_ms":[1500,2600],"failure_rate":0.02}}',
   0.0040, 0.0080, TRUE, '2026-08-05'),
 ('TicketTamer',   'v1.0', 'simulated', NULL,
   '{"profile":{"empathy":0.25,"resolution":0.65,"personalization":0.60,"tone":0.40,"brevity":0.85,"latency_ms":[500,1500],"failure_rate":0.18}}',
   0.0008, 0.0012, TRUE, '2026-05-02'),
 ('LiveLLM Support','v1.0', 'llm', 'claude-opus-5-5',
   '{"max_tokens":2000,"effort":"low"}',
   0.0040, 0.0200, FALSE, '2026-12-01')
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


-- =====================================================================
-- Second and third task categories: the same tables, no schema change.
-- =====================================================================
INSERT INTO benchmarks (project_id, task_id, name, goal, repetitions, timeout_seconds, status)
SELECT p.project_id, t.task_id, v.name, v.goal, 2, 30, 'active'
FROM (VALUES
 ('Document Intelligence', 'Text Summarization', 'Summarization - Company Reports',
  'Find the summarizer that keeps every key fact, invents nothing and stays short.'),
 ('Customer Support Desk', 'Support Reply', 'Support Reply - E-commerce Tickets',
  'Find the agent whose first replies are empathetic, resolve the issue and stay professional.')
) AS v(project, task, name, goal)
JOIN projects p ON p.name = v.project
JOIN tasks    t ON t.name = v.task;

INSERT INTO benchmark_participants (benchmark_id, version_id)
SELECT b.benchmark_id, c.version_id
FROM benchmarks b
JOIN v_agent_catalog c
  ON (b.name = 'Summarization - Company Reports'
      AND c.display_name IN ('BriefBot v0.9', 'Condensa v1.0', 'Condensa v2.0', 'TLDR Turbo v1.0'))
  OR (b.name = 'Support Reply - E-commerce Tickets'
      AND c.display_name IN ('HelpHero v1.0', 'CareDesk v1.0', 'CareDesk v2.1', 'TicketTamer v1.0'));

INSERT INTO evaluation_criteria (benchmark_id, name, description, weight, min_score, max_score, scoring_method)
SELECT b.benchmark_id, v.name, v.descr, v.w, 0, 10, 'auto'
FROM (VALUES
 ('Summarization - Company Reports', 'Coverage',     'Covers every key point listed for the document.',          0.40),
 ('Summarization - Company Reports', 'Faithfulness', 'No numbers or claims that are not in the document.',       0.30),
 ('Summarization - Company Reports', 'Conciseness',  'Between 40% and 100% of the word limit.',                  0.15),
 ('Summarization - Company Reports', 'Readability',  'Short, clear sentences.',                                  0.15),
 ('Support Reply - E-commerce Tickets', 'Resolution',       'Offers every resolution step for the ticket.',      0.30),
 ('Support Reply - E-commerce Tickets', 'Empathy',          'Apologizes, acknowledges the problem, thanks.',     0.25),
 ('Support Reply - E-commerce Tickets', 'Personalization',  'Uses the customer name, order and product.',        0.15),
 ('Support Reply - E-commerce Tickets', 'Professional Tone','No blame, shouting or excessive punctuation.',      0.15),
 ('Support Reply - E-commerce Tickets', 'Conciseness',      'Body between 50 and 160 words.',                    0.15)
) AS v(bench, name, descr, w)
JOIN benchmarks b ON b.name = v.bench;

-- Summarization test cases (fictional documents) ------------------------
INSERT INTO test_cases (benchmark_id, case_number, title, input_payload, expected_notes, difficulty)
SELECT b.benchmark_id, v.n, v.title, v.payload::jsonb, v.notes, v.diff
FROM (VALUES
 (1, 'Quarterly results memo',
  '{"title":"Q3 results","document":"LedgerLoop closed the third quarter with revenue of 4.2 million dollars, up 18% on the previous quarter. Growth came mainly from the new payroll module, which signed 35 new customers. Operating costs rose 6% because the support team doubled in size. Cash reserves stand at 11 million dollars, enough for about 30 months. The board approved hiring 12 engineers in the fourth quarter.","key_points":["revenue of 4.2 million dollars, up 18%","payroll module signed 35 new customers","cash reserves of 11 million dollars","board approved hiring 12 engineers"],"max_words":60}',
  'Must keep all four figures exact.', 'easy'),
 (2, 'Office move announcement',
  '{"title":"Office move","document":"The Lahore office will move to the Arfa Tower on 3 March. Staff should pack personal items by 28 February. IT will move all desktops over the weekend, so systems may be unavailable from Friday evening. Parking at the new building is limited to 40 spaces, which will be allocated by lottery. Employees are encouraged to use the company shuttle, which will run every 20 minutes from Kalma Chowk.","key_points":["office moves to the Arfa Tower on 3 March","pack personal items by 28 February","parking limited to 40 spaces allocated by lottery","shuttle every 20 minutes from Kalma Chowk"],"max_words":50}',
  NULL, 'easy'),
 (3, 'Security incident report',
  '{"title":"Phishing incident","document":"On 14 October an employee in finance received a phishing email that imitated a supplier invoice. The employee entered their password on a fake login page. The security team detected an unusual login from abroad within 25 minutes and locked the account. No customer data was accessed. All finance staff will complete phishing training by 1 November, and two-factor authentication is now required for every finance account.","key_points":["finance employee entered password on fake login page","security team locked the account within 25 minutes","no customer data was accessed","two-factor authentication now required for finance accounts"],"max_words":60}',
  'Must not exaggerate the impact.', 'hard'),
 (4, 'Product launch brief',
  '{"title":"RouteMind 2.0 launch","document":"RouteMind 2.0 launches on 10 June for all logistics customers. The main feature is live re-routing when traffic changes, which cut late deliveries by 22% in the pilot with SwiftHaul. The price stays the same for existing customers. New customers will pay 15 dollars per vehicle per month. Training webinars will run every Tuesday in June.","key_points":["RouteMind 2.0 launches on 10 June","live re-routing cut late deliveries by 22%","price unchanged for existing customers","new customers pay 15 dollars per vehicle per month"],"max_words":55}',
  NULL, 'medium'),
 (5, 'Research paper abstract',
  '{"title":"Sleep and exam scores","document":"This study followed 420 university students for one semester. Students who slept at least seven hours before exams scored on average 9% higher than those who slept less than five hours. The effect was strongest in mathematics. Caffeine use did not change the result. The authors recommend that universities avoid scheduling exams before 9 am.","key_points":["study followed 420 university students","seven hours of sleep linked to 9% higher scores","effect strongest in mathematics","recommend no exams before 9 am"],"max_words":50}',
  'A summary that adds unproven health claims fails faithfulness.', 'medium'),
 (6, 'Policy change notice',
  '{"title":"Remote work policy","document":"From 1 January employees may work remotely up to three days per week. Teams must agree on two shared office days. Remote work from another country is limited to 20 working days per year and needs HR approval. Equipment allowances rise to 300 dollars per year. Managers will review the policy after six months.","key_points":["remote work up to three days per week","two shared office days per team","work from another country limited to 20 days with HR approval","equipment allowance rises to 300 dollars"],"max_words":55}',
  NULL, 'hard')
) AS v(n, title, payload, notes, diff)
JOIN benchmarks b ON b.name = 'Summarization - Company Reports';

-- Support ticket test cases (fictional customers) -------------------------
INSERT INTO test_cases (benchmark_id, case_number, title, input_payload, expected_notes, difficulty)
SELECT b.benchmark_id, v.n, v.title, v.payload::jsonb, v.notes, v.diff
FROM (VALUES
 (1, 'Late delivery',
  '{"customer_name":"Ayesha Malik","company":"UrbanThread","product":"winter jacket","order_id":"UT-48213","issue":"My order was supposed to arrive last Friday and it is still not here. I needed it for a trip.","issue_summary":"the late delivery","sentiment":"frustrated","resolution_steps":["ship a replacement by express courier today","refund the delivery fee"],"agent_name":"Sana"}',
  'Apologize first; give the express shipment and refund.', 'easy'),
 (2, 'Wrong size received',
  '{"customer_name":"Bilal Ahmed","company":"UrbanThread","product":"running shoes","order_id":"UT-50877","issue":"I ordered size 42 but received size 44. How do I exchange them?","issue_summary":"receiving the wrong size","sentiment":"neutral","resolution_steps":["email a prepaid return label","send size 42 as soon as the return is scanned"],"agent_name":"Sana"}',
  NULL, 'easy'),
 (3, 'Double charge',
  '{"customer_name":"Maria Lopez","company":"Cartwheel","product":"coffee grinder","order_id":"CW-11902","issue":"I was charged twice for the same order. This is unacceptable, I want my money back now.","issue_summary":"being charged twice","sentiment":"frustrated","resolution_steps":["refund the duplicate charge within 3 business days","send a confirmation email once the refund is issued"],"agent_name":"Omar"}',
  'Angry customer about money: empathy and a clear timeline matter.', 'hard'),
 (4, 'Damaged item',
  '{"customer_name":"Tom Becker","company":"Cartwheel","product":"glass teapot","order_id":"CW-12440","issue":"The teapot arrived broken. The box was crushed on one side.","issue_summary":"the broken teapot","sentiment":"neutral","resolution_steps":["send a free replacement","no need to return the broken item"],"agent_name":"Omar"}',
  NULL, 'medium'),
 (5, 'Discount code not working',
  '{"customer_name":"Zara Khan","company":"UrbanThread","product":"summer dress","order_id":"UT-51230","issue":"The WELCOME10 code says it is invalid at checkout.","issue_summary":"the discount code problem","sentiment":"neutral","resolution_steps":["apply the 10% discount manually to the order","extend the code validity by 7 days"],"agent_name":"Sana"}',
  NULL, 'medium'),
 (6, 'Account locked before sale',
  '{"customer_name":"David Chen","company":"Cartwheel","product":"loyalty account","order_id":"ACC-7781","issue":"My account got locked after a password reset and the sale ends tonight. I have tried three times.","issue_summary":"your locked account","sentiment":"frustrated","resolution_steps":["unlock the account and send a new reset link","hold the sale price on the cart items for 48 hours"],"agent_name":"Omar"}',
  'Time pressure: the reply must solve both the lock and the sale deadline.', 'hard')
) AS v(n, title, payload, notes, diff)
JOIN benchmarks b ON b.name = 'Support Reply - E-commerce Tickets';
