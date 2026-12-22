-- =====================================================================
-- ModelPilot — 08_more_benchmarks.sql
-- 13 more benchmarks (17 in total) across 6 task categories:
--   * 7 new benchmarks for the existing tasks (email, summarization, support)
--   * 3 new tasks with their own agents: SQL Query Generation,
--     Review Sentiment Classification, Product Description (2 benchmarks each)
-- Same tables, no schema change: a new category is just rows.
-- Safe to load on top of 05_seed.sql (also into a database that already has runs).
-- =====================================================================
SET search_path TO modelpilot, public;

-- New task categories ---------------------------------------------------
INSERT INTO tasks (name, description, output_type) VALUES
 ('SQL Query Generation',            'Write one PostgreSQL query that answers a question about a given schema.', 'code'),
 ('Review Sentiment Classification', 'Label a customer review as positive, negative or neutral and give a reason.', 'label'),
 ('Product Description',             'Write a short, honest online-store product description.',                   'text')
ON CONFLICT (name) DO NOTHING;

-- New projects ----------------------------------------------------------
INSERT INTO projects (owner_id, name, description)
SELECT u.user_id, v.name, v.descr
FROM (VALUES
 ('saad@modelpilot.local',     'Data Team Copilot',     'Choose the agent that turns business questions into SQL.'),
 ('mubashir@modelpilot.local', 'App Feedback Insights', 'Choose the agent that sorts customer reviews by sentiment.'),
 ('joun@modelpilot.local',     'Online Store Content',  'Choose the agent that writes product pages for the shop.')
) AS v(email, name, descr)
JOIN users u ON u.email = v.email
ON CONFLICT (owner_id, name) DO NOTHING;

-- Agents for the new tasks (all fictional) ------------------------------
INSERT INTO agents (task_id, created_by, name, provider, description)
SELECT t.task_id, u.user_id, v.name, v.provider, v.descr
FROM (VALUES
  ('SQL Query Generation',            'SQLSprint',  'Northwind Labs', 'Very fast; often forgets a JOIN or GROUP BY.'),
  ('SQL Query Generation',            'QueryPilot', 'Lumen AI',       'Careful SQL writer; v2 is faster and cleaner.'),
  ('SQL Query Generation',            'JoinJockey', 'Forge Systems',  'Cheapest; messy one-line queries with chatter.'),
  ('Review Sentiment Classification', 'MoodMeter',  'Northwind Labs', 'Quick labels, thin explanations.'),
  ('Review Sentiment Classification', 'ToneScan',   'Lumen AI',       'Accurate labels with aspect-based reasons.'),
  ('Review Sentiment Classification', 'VibeCheck',  'Forge Systems',  'Cheap; ignores the answer format and mislabels mixed reviews.'),
  ('Product Description',             'BlurbBot',   'Northwind Labs', 'Short and safe, skips features.'),
  ('Product Description',             'CopyCraft',  'Lumen AI',       'Covers every feature for the right audience.'),
  ('Product Description',             'HypeWriter', 'Forge Systems',  'Cheap, long and full of hard-sell phrases.')
) AS v(task, name, provider, descr)
JOIN tasks t ON t.name = v.task
JOIN users u ON u.email = 'mubashir@modelpilot.local'
ON CONFLICT (task_id, name) DO NOTHING;

INSERT INTO agent_versions (agent_id, version_label, adapter_type, config,
                            cost_per_1k_input_tokens, cost_per_1k_output_tokens, is_active, released_at)
SELECT a.agent_id, v.label, 'simulated', v.cfg::jsonb, v.cin, v.cout, TRUE, v.released::date
FROM (VALUES
 -- SQL: traits accuracy / syntax / style / brevity
 ('SQLSprint',  'v1.0', '{"profile":{"accuracy":0.40,"syntax":0.80,"style":0.60,"brevity":0.90,"latency_ms":[300,800],"failure_rate":0.06}}', 0.0010, 0.0020, '2026-04-01'),
 ('QueryPilot', 'v1.0', '{"profile":{"accuracy":0.85,"syntax":0.85,"style":0.85,"brevity":0.60,"latency_ms":[2500,4500],"failure_rate":0.05}}', 0.0070, 0.0140, '2026-03-10'),
 ('QueryPilot', 'v2.0', '{"profile":{"accuracy":0.95,"syntax":0.97,"style":0.95,"brevity":0.90,"latency_ms":[500,1100],"failure_rate":0.01}}', 0.0020, 0.0040, '2026-10-01'),
 ('JoinJockey', 'v1.0', '{"profile":{"accuracy":0.60,"syntax":0.45,"style":0.30,"brevity":0.70,"latency_ms":[600,1600],"failure_rate":0.14}}', 0.0006, 0.0010, '2026-06-15'),
 -- Sentiment: traits accuracy / explanation / format / brevity
 ('MoodMeter',  'v1.0', '{"profile":{"accuracy":0.65,"explanation":0.30,"format":0.90,"brevity":0.95,"latency_ms":[200,500],"failure_rate":0.05}}', 0.0008, 0.0010, '2026-02-01'),
 ('ToneScan',   'v1.0', '{"profile":{"accuracy":0.85,"explanation":0.80,"format":0.85,"brevity":0.70,"latency_ms":[1500,3000],"failure_rate":0.04}}', 0.0050, 0.0100, '2026-01-15'),
 ('ToneScan',   'v2.0', '{"profile":{"accuracy":0.96,"explanation":0.92,"format":0.97,"brevity":0.90,"latency_ms":[300,700],"failure_rate":0.01}}', 0.0012, 0.0024, '2026-09-20'),
 ('VibeCheck',  'v1.0', '{"profile":{"accuracy":0.60,"explanation":0.55,"format":0.35,"brevity":0.75,"latency_ms":[300,900],"failure_rate":0.10}}',  0.0004, 0.0006, '2026-07-01'),
 -- Product description: traits coverage / audience / tone / brevity
 ('BlurbBot',   'v1.0', '{"profile":{"coverage":0.35,"audience":0.50,"tone":0.95,"brevity":0.95,"latency_ms":[400,900],"failure_rate":0.04}}', 0.0010, 0.0015, '2026-03-05'),
 ('CopyCraft',  'v1.0', '{"profile":{"coverage":0.85,"audience":0.85,"tone":0.85,"brevity":0.55,"latency_ms":[3000,5000],"failure_rate":0.05}}', 0.0080, 0.0160, '2026-02-20'),
 ('CopyCraft',  'v2.0', '{"profile":{"coverage":0.95,"audience":0.93,"tone":0.95,"brevity":0.90,"latency_ms":[600,1300],"failure_rate":0.01}}', 0.0020, 0.0040, '2026-10-10'),
 ('HypeWriter', 'v1.0', '{"profile":{"coverage":0.70,"audience":0.40,"tone":0.20,"brevity":0.35,"latency_ms":[700,1800],"failure_rate":0.15}}', 0.0005, 0.0008, '2026-06-01')
) AS v(agent, label, cfg, cin, cout, released)
JOIN agents a ON a.name = v.agent
ON CONFLICT (agent_id, version_label) DO NOTHING;

-- The 13 new benchmarks ---------------------------------------------------
INSERT INTO benchmarks (project_id, task_id, name, goal, repetitions, timeout_seconds, status)
SELECT p.project_id, t.task_id, v.name, v.goal, 2, 30, 'active'
FROM (VALUES
 ('Outbound Sales Assistant', 'Cold Email Generation', 'Cold Email - Healthcare Clinics',
  'Which agent writes formal, personalized emails to clinic managers without sounding pushy?'),
 ('Outbound Sales Assistant', 'Cold Email Generation', 'Cold Email - Startup Founders',
  'Which agent writes short, direct emails that busy founders will actually answer?'),
 ('Document Intelligence', 'Text Summarization', 'Summarization - Meeting Minutes',
  'Which agent turns meeting notes into a short summary that keeps every decision?'),
 ('Document Intelligence', 'Text Summarization', 'Summarization - News Briefs',
  'Which agent summarizes news stories without adding numbers or hype?'),
 ('Customer Support Desk', 'Support Reply', 'Support Reply - Banking App',
  'Which agent calms worried banking customers and fixes the problem clearly?'),
 ('Customer Support Desk', 'Support Reply', 'Support Reply - Airline Bookings',
  'Which agent handles flight problems politely and offers every fix?'),
 ('Customer Support Desk', 'Support Reply', 'Support Reply - SaaS Subscriptions',
  'Which agent answers billing and account tickets for a software subscription best?'),
 ('Data Team Copilot', 'SQL Query Generation', 'SQL - Online Store Database',
  'Which agent writes correct, readable SQL for sales questions about our shop?'),
 ('Data Team Copilot', 'SQL Query Generation', 'SQL - University Database',
  'Which agent answers university records questions with correct joins and grouping?'),
 ('App Feedback Insights', 'Review Sentiment Classification', 'Sentiment - App Store Reviews',
  'Which agent labels app reviews correctly and explains why?'),
 ('App Feedback Insights', 'Review Sentiment Classification', 'Sentiment - Restaurant Reviews',
  'Which agent labels restaurant reviews correctly, including mixed ones?'),
 ('Online Store Content', 'Product Description', 'Product Descriptions - Electronics',
  'Which agent writes honest gadget descriptions that mention every key feature?'),
 ('Online Store Content', 'Product Description', 'Product Descriptions - Home & Kitchen',
  'Which agent writes friendly home-product descriptions for the right shopper?')
) AS v(project, task, name, goal)
JOIN projects p ON p.name = v.project
JOIN tasks    t ON t.name = v.task
ON CONFLICT (project_id, name) DO NOTHING;

-- Participants: every new benchmark gets the four simulated versions of its task
INSERT INTO benchmark_participants (benchmark_id, version_id)
SELECT b.benchmark_id, c.version_id
FROM benchmarks b
JOIN tasks t ON t.task_id = b.task_id
JOIN (VALUES
  ('Cold Email Generation', ARRAY['SwiftMail v1.0','ProseCraft v1.0','ProseCraft v2.0','PipelineForge v1.0']),
  ('Text Summarization',    ARRAY['BriefBot v0.9','Condensa v1.0','Condensa v2.0','TLDR Turbo v1.0']),
  ('Support Reply',         ARRAY['HelpHero v1.0','CareDesk v1.0','CareDesk v2.1','TicketTamer v1.0']),
  ('SQL Query Generation',  ARRAY['SQLSprint v1.0','QueryPilot v1.0','QueryPilot v2.0','JoinJockey v1.0']),
  ('Review Sentiment Classification', ARRAY['MoodMeter v1.0','ToneScan v1.0','ToneScan v2.0','VibeCheck v1.0']),
  ('Product Description',   ARRAY['BlurbBot v1.0','CopyCraft v1.0','CopyCraft v2.0','HypeWriter v1.0'])
) AS m(task, versions) ON m.task = t.name
JOIN v_agent_catalog c ON c.task_id = t.task_id AND c.display_name = ANY (m.versions)
WHERE b.name IN ('Cold Email - Healthcare Clinics', 'Cold Email - Startup Founders',
                 'Summarization - Meeting Minutes', 'Summarization - News Briefs',
                 'Support Reply - Banking App', 'Support Reply - Airline Bookings', 'Support Reply - SaaS Subscriptions',
                 'SQL - Online Store Database', 'SQL - University Database',
                 'Sentiment - App Store Reviews', 'Sentiment - Restaurant Reviews',
                 'Product Descriptions - Electronics', 'Product Descriptions - Home & Kitchen')
ON CONFLICT DO NOTHING;

-- Criteria: one template per task category (weights sum to 1.0) ----------
INSERT INTO evaluation_criteria (benchmark_id, name, description, weight, min_score, max_score, scoring_method)
SELECT b.benchmark_id, c.name, c.descr, c.w, 0, 10, 'auto'
FROM benchmarks b
JOIN tasks t ON t.task_id = b.task_id
JOIN (VALUES
 ('Cold Email Generation', 'Personalization',   'Mentions the prospect, company and their specific pain point.', 0.30),
 ('Cold Email Generation', 'Clarity',           'Readable sentences and a clear value proposition.',              0.20),
 ('Cold Email Generation', 'Call to Action',    'Ends with one specific, low-friction next step.',                0.20),
 ('Cold Email Generation', 'Professional Tone', 'Polite, no spam words, no excessive punctuation or caps.',       0.15),
 ('Cold Email Generation', 'Conciseness',       'Body between 60 and 150 words.',                                  0.15),
 ('Text Summarization', 'Coverage',     'Covers every key point listed for the document.',     0.40),
 ('Text Summarization', 'Faithfulness', 'No numbers or claims that are not in the document.',  0.30),
 ('Text Summarization', 'Conciseness',  'Between 40% and 100% of the word limit.',             0.15),
 ('Text Summarization', 'Readability',  'Short, clear sentences.',                             0.15),
 ('Support Reply', 'Resolution',        'Offers every resolution step for the ticket.',  0.30),
 ('Support Reply', 'Empathy',           'Apologizes, acknowledges the problem, thanks.', 0.25),
 ('Support Reply', 'Personalization',   'Uses the customer name, ticket and product.',   0.15),
 ('Support Reply', 'Professional Tone', 'No blame, shouting or excessive punctuation.',  0.15),
 ('Support Reply', 'Conciseness',       'Body between 50 and 160 words.',                0.15),
 ('SQL Query Generation', 'Correctness',  'Uses every clause and table the right answer needs.',        0.45),
 ('SQL Query Generation', 'Valid Syntax', 'One statement: starts with SELECT/WITH, ends with ;, no chatter.', 0.25),
 ('SQL Query Generation', 'Readability',  'Upper-case keywords, one clause per line.',                   0.15),
 ('SQL Query Generation', 'Conciseness',  'About as long as the reference answer.',                      0.15),
 ('Review Sentiment Classification', 'Accuracy',    'The label matches the correct sentiment.',      0.50),
 ('Review Sentiment Classification', 'Explanation', 'The reason names what the customer talks about.', 0.20),
 ('Review Sentiment Classification', 'Format',      'Exactly a "Label:" line and a "Reason:" line.', 0.20),
 ('Review Sentiment Classification', 'Conciseness', 'Between 6 and 40 words.',                       0.10),
 ('Product Description', 'Feature Coverage',  'Mentions every listed feature.',              0.35),
 ('Product Description', 'Audience Fit',      'Speaks to the target shopper ("you").',      0.20),
 ('Product Description', 'Professional Tone', 'Honest: no hard-sell phrases or shouting.',  0.20),
 ('Product Description', 'Conciseness',       'Between 40% and 100% of the word limit.',     0.25)
) AS c(task, name, descr, w) ON c.task = t.name
WHERE b.name IN ('Cold Email - Healthcare Clinics', 'Cold Email - Startup Founders',
                 'Summarization - Meeting Minutes', 'Summarization - News Briefs',
                 'Support Reply - Banking App', 'Support Reply - Airline Bookings', 'Support Reply - SaaS Subscriptions',
                 'SQL - Online Store Database', 'SQL - University Database',
                 'Sentiment - App Store Reviews', 'Sentiment - Restaurant Reviews',
                 'Product Descriptions - Electronics', 'Product Descriptions - Home & Kitchen')
ON CONFLICT (benchmark_id, name) DO NOTHING;

-- Test cases (all fictional) ----------------------------------------------
INSERT INTO test_cases (benchmark_id, case_number, title, input_payload, expected_notes, difficulty)
SELECT b.benchmark_id, v.n, v.title, v.payload::jsonb, v.notes, v.diff
FROM (VALUES
 -- Cold Email - Healthcare Clinics
 ('Cold Email - Healthcare Clinics', 1, 'Dental clinic - missed appointments',
  '{"prospect_name":"Dr. Nadia Hussain","title":"Practice Owner","company":"BrightSmile Dental","industry":"Healthcare","company_size":18,"pain_point":"one in five patients miss their appointment","product":"RemindMe SMS reminders","sender_name":"Saad","goal":"book a 15-minute demo"}',
  'Formal, short, mention the no-show rate.', 'easy'),
 ('Cold Email - Healthcare Clinics', 2, 'Physiotherapy chain - paper intake forms',
  '{"prospect_name":"James Whitaker","title":"Operations Manager","company":"MoveWell Physio","industry":"Healthcare","company_size":140,"pain_point":"patients fill paper forms for 15 minutes before each visit","product":"IntakeFlow digital forms","sender_name":"Mubashir","goal":"share a case study"}',
  NULL, 'medium'),
 ('Cold Email - Healthcare Clinics', 3, 'Diagnostic lab - slow report delivery',
  '{"prospect_name":"Dr. Farah Siddiqui","title":"Lab Director","company":"ClearPath Diagnostics","industry":"Healthcare","company_size":300,"pain_point":"test reports reach doctors after 48 hours","product":"LabLink instant results portal","sender_name":"Joun","goal":"book a 15-minute demo"}',
  'Regulated industry: no hype, no guarantees.', 'hard'),
 ('Cold Email - Healthcare Clinics', 4, 'Pediatric clinic - phone queues',
  '{"prospect_name":"Emily Carter","title":"Clinic Manager","company":"Little Steps Pediatrics","industry":"Healthcare","company_size":35,"pain_point":"parents wait 20 minutes on hold to book a visit","product":"BookEasy online scheduling","sender_name":"Saad","goal":"start a free pilot"}',
  NULL, 'medium'),
 -- Cold Email - Startup Founders
 ('Cold Email - Startup Founders', 1, 'Seed-stage fintech - investor updates',
  '{"prospect_name":"Ali Rehman","title":"Co-founder","company":"Paysa","industry":"Fintech","company_size":12,"pain_point":"monthly investor updates take a full day to write","product":"UpdateKit investor reporting","sender_name":"Joun","goal":"book a 15-minute demo"}',
  'Founder: short and direct.', 'easy'),
 ('Cold Email - Startup Founders', 2, 'Marketplace startup - fake listings',
  '{"prospect_name":"Sofia Rossi","title":"Founder & CEO","company":"Rentora","industry":"Marketplace","company_size":30,"pain_point":"8% of new listings are fake","product":"TrustScan listing verification","sender_name":"Saad","goal":"start a free pilot"}',
  NULL, 'medium'),
 ('Cold Email - Startup Founders', 3, 'AI startup - GPU bills',
  '{"prospect_name":"Kenji Watanabe","title":"CTO & Co-founder","company":"Inferly","industry":"AI","company_size":22,"pain_point":"GPU spend doubled in three months","product":"GPUWise usage optimizer","sender_name":"Mubashir","goal":"book a 15-minute demo"}',
  'Technical founder: no fluff.', 'hard'),
 ('Cold Email - Startup Founders', 4, 'D2C brand - returns',
  '{"prospect_name":"Mariam Javed","title":"Founder","company":"Kora Living","industry":"E-commerce","company_size":15,"pain_point":"returns eat 12% of revenue","product":"ReturnSense fit advice","sender_name":"Joun","goal":"share a case study"}',
  NULL, 'medium'),
 -- Summarization - Meeting Minutes
 ('Summarization - Meeting Minutes', 1, 'Weekly product sync',
  '{"title":"Product sync 12 May","document":"The team reviewed the mobile app release. Testing found 14 bugs, of which 3 are critical. The release moves from 20 May to 27 May so the critical bugs can be fixed. Design will deliver the new onboarding screens by Friday. Marketing will pause the launch campaign until the new date is confirmed.","key_points":["testing found 14 bugs, 3 critical","release moves from 20 May to 27 May","design delivers onboarding screens by Friday","marketing pauses the launch campaign"],"max_words":55}',
  'All four decisions must survive.', 'easy'),
 ('Summarization - Meeting Minutes', 2, 'Budget review',
  '{"title":"Q4 budget review","document":"Finance presented the fourth-quarter budget of 2.5 million dollars. Travel spending will be cut by 30% and replaced with video meetings. The training budget stays at 120 thousand dollars. Two open sales roles are frozen until January. Department heads must submit revised plans by 15 October.","key_points":["fourth-quarter budget of 2.5 million dollars","travel spending cut by 30%","two open sales roles frozen until January","revised plans due by 15 October"],"max_words":55}',
  NULL, 'medium'),
 ('Summarization - Meeting Minutes', 3, 'Hiring committee',
  '{"title":"Hiring committee","document":"The committee interviewed five candidates for the data engineer role. Two candidates passed the technical test. The committee chose Ahmed Raza, who will start on 1 September. The second candidate will be kept for a future opening. HR will send the offer letter this week.","key_points":["five candidates interviewed for data engineer","Ahmed Raza chosen, starts 1 September","second candidate kept for future opening","HR sends offer letter this week"],"max_words":50}',
  NULL, 'easy'),
 ('Summarization - Meeting Minutes', 4, 'Incident retrospective',
  '{"title":"Outage retrospective","document":"The checkout service was down for 47 minutes on Saturday. The cause was an expired security certificate. About 900 orders failed during the outage. The team will add automatic certificate renewal and an alert 14 days before expiry. Affected customers will receive a 10% discount code.","key_points":["checkout down for 47 minutes","cause was an expired security certificate","about 900 orders failed","automatic renewal and alert 14 days before expiry"],"max_words":55}',
  'Do not exaggerate the impact.', 'hard'),
 -- Summarization - News Briefs
 ('Summarization - News Briefs', 1, 'City metro extension',
  '{"title":"Metro extension","document":"The city council approved a 9 kilometre extension of the green metro line. The project will add six new stations and cost 780 million dollars. Construction starts in March and should finish in 2029. Officials expect 60 thousand extra daily riders. Bus routes along the corridor will be redesigned.","key_points":["9 kilometre extension of the green line approved","six new stations costing 780 million dollars","construction starts in March, finishes in 2029","60 thousand extra daily riders expected"],"max_words":55}',
  NULL, 'easy'),
 ('Summarization - News Briefs', 2, 'Heatwave warning',
  '{"title":"Heatwave","document":"The weather service issued a heatwave warning for the next five days, with temperatures up to 46 degrees. Schools will close at noon. Hospitals have opened extra cooling rooms. Residents are asked to avoid going outside between 12 and 4 pm and to drink plenty of water.","key_points":["heatwave warning for five days","temperatures up to 46 degrees","schools close at noon","avoid going outside between 12 and 4 pm"],"max_words":50}',
  'Must not add health statistics.', 'medium'),
 ('Summarization - News Briefs', 3, 'Tech company layoffs',
  '{"title":"Layoffs at Nimbus","document":"Cloud company Nimbus will cut 400 jobs, about 7% of its staff. The company said slower growth in its storage business caused the decision. Affected employees will receive four months of pay. Nimbus will keep hiring in its security team. Its shares fell 3% after the announcement.","key_points":["Nimbus cuts 400 jobs, about 7% of staff","slower growth in storage business","four months of pay for affected employees","shares fell 3%"],"max_words":55}',
  NULL, 'medium'),
 ('Summarization - News Briefs', 4, 'Football final',
  '{"title":"Cup final","document":"Riverside FC won the national cup final 2-1 against Harbor United. Striker Leo Santos scored both goals, the winner in the 88th minute. It is the club''s first cup since 2011. About 52 thousand fans attended the match. The team will hold a parade on Sunday.","key_points":["Riverside FC won the final 2-1 against Harbor United","Leo Santos scored both goals, winner in the 88th minute","first cup since 2011","parade on Sunday"],"max_words":50}',
  NULL, 'hard'),
 -- Support Reply - Banking App
 ('Support Reply - Banking App', 1, 'Card blocked abroad',
  '{"customer_name":"Hamza Ali","company":"NovaBank","product":"debit card","order_id":"NB-30211","issue":"My card was blocked while I am travelling in Turkey. I cannot pay for my hotel.","issue_summary":"your blocked card","sentiment":"frustrated","resolution_steps":["unblock the card right away","add Turkey to your travel notice"],"agent_name":"Rida"}',
  'Urgent: unblock first, explain the travel notice.', 'hard'),
 ('Support Reply - Banking App', 2, 'Transfer pending',
  '{"customer_name":"Grace Lee","company":"NovaBank","product":"mobile app","order_id":"NB-30544","issue":"I sent money to my landlord yesterday and it still shows pending.","issue_summary":"the pending transfer","sentiment":"neutral","resolution_steps":["confirm the transfer will arrive by 5 pm today","send the payment receipt by email"],"agent_name":"Rida"}',
  NULL, 'easy'),
 ('Support Reply - Banking App', 3, 'Unknown charge',
  '{"customer_name":"Usman Tariq","company":"NovaBank","product":"credit card","order_id":"NB-30790","issue":"There is a charge of 89 dollars from a shop I have never heard of.","issue_summary":"the unknown charge","sentiment":"frustrated","resolution_steps":["freeze the card and send a new one","open a dispute for the 89 dollar charge"],"agent_name":"Kamran"}',
  'Security issue: reassure and act.', 'hard'),
 ('Support Reply - Banking App', 4, 'App login loop',
  '{"customer_name":"Olivia Brown","company":"NovaBank","product":"mobile app","order_id":"NB-31002","issue":"The app keeps asking me to log in again after every screen.","issue_summary":"the login loop","sentiment":"neutral","resolution_steps":["update the app to version 5.2","reset the saved login on your phone"],"agent_name":"Kamran"}',
  NULL, 'medium'),
 -- Support Reply - Airline Bookings
 ('Support Reply - Airline Bookings', 1, 'Flight cancelled',
  '{"customer_name":"Ahmed Khan","company":"SkyLine Air","product":"flight SL-204","order_id":"BK-77120","issue":"My flight to Dubai was cancelled and nobody told me why.","issue_summary":"the cancelled flight","sentiment":"frustrated","resolution_steps":["rebook you on tomorrow''s 9 am flight","offer a full refund instead if you prefer"],"agent_name":"Laila"}',
  'Give both options clearly.', 'hard'),
 ('Support Reply - Airline Bookings', 2, 'Lost baggage',
  '{"customer_name":"Chloe Martin","company":"SkyLine Air","product":"checked baggage","order_id":"BK-77455","issue":"My suitcase did not arrive in London.","issue_summary":"your missing suitcase","sentiment":"frustrated","resolution_steps":["deliver the suitcase to your hotel within 24 hours","cover essential purchases up to 100 dollars"],"agent_name":"Laila"}',
  NULL, 'medium'),
 ('Support Reply - Airline Bookings', 3, 'Name spelling error',
  '{"customer_name":"Sana Iqbal","company":"SkyLine Air","product":"booking","order_id":"BK-77803","issue":"My last name is spelled wrong on the ticket.","issue_summary":"the spelling mistake on your ticket","sentiment":"neutral","resolution_steps":["correct the name free of charge","send the updated e-ticket"],"agent_name":"Faisal"}',
  NULL, 'easy'),
 ('Support Reply - Airline Bookings', 4, 'Seat not assigned',
  '{"customer_name":"Peter Novak","company":"SkyLine Air","product":"flight SL-519","order_id":"BK-78010","issue":"I paid for a window seat but the app shows no seat.","issue_summary":"the missing seat","sentiment":"neutral","resolution_steps":["assign window seat 14A","refund the seat fee if the seat changes"],"agent_name":"Faisal"}',
  NULL, 'easy'),
 -- Support Reply - SaaS Subscriptions
 ('Support Reply - SaaS Subscriptions', 1, 'Charged after cancelling',
  '{"customer_name":"Rachel Green","company":"Taskly","product":"Pro plan","order_id":"SUB-4410","issue":"I cancelled last month but you charged me again.","issue_summary":"the charge after cancelling","sentiment":"frustrated","resolution_steps":["refund the last charge within 5 days","confirm the subscription is fully cancelled"],"agent_name":"Noor"}',
  'Money issue: empathy and a timeline.', 'hard'),
 ('Support Reply - SaaS Subscriptions', 2, 'Add team members',
  '{"customer_name":"Imran Shah","company":"Taskly","product":"Team plan","order_id":"SUB-4522","issue":"How do I add three more people to my team?","issue_summary":"adding team members","sentiment":"neutral","resolution_steps":["add three seats to your plan","send invite links to the new members"],"agent_name":"Noor"}',
  NULL, 'easy'),
 ('Support Reply - SaaS Subscriptions', 3, 'Data export',
  '{"customer_name":"Hannah Schmidt","company":"Taskly","product":"Business plan","order_id":"SUB-4630","issue":"We are leaving and need all our projects exported.","issue_summary":"exporting your data","sentiment":"neutral","resolution_steps":["prepare a full CSV export within 24 hours","keep the account readable for 30 days"],"agent_name":"Bilal"}',
  'Leaving customer: stay helpful.', 'medium'),
 ('Support Reply - SaaS Subscriptions', 4, 'Invoice missing tax ID',
  '{"customer_name":"Diego Alvarez","company":"Taskly","product":"Pro plan","order_id":"SUB-4718","issue":"My invoice is missing our company tax ID and accounting rejected it.","issue_summary":"the missing tax ID","sentiment":"frustrated","resolution_steps":["add the tax ID to your billing profile","reissue the invoice today"],"agent_name":"Bilal"}',
  NULL, 'medium')
) AS v(bench, n, title, payload, notes, diff)
JOIN benchmarks b ON b.name = v.bench
ON CONFLICT (benchmark_id, case_number) DO NOTHING;

-- SQL, sentiment and product-description test cases -----------------------
INSERT INTO test_cases (benchmark_id, case_number, title, input_payload, expected_notes, difficulty)
SELECT b.benchmark_id, v.n, v.title, v.payload::jsonb, v.notes, v.diff
FROM (VALUES
 -- SQL - Online Store Database
 ('SQL - Online Store Database', 1, 'Revenue per city',
  '{"question":"What is the total order revenue per customer city, highest first?","schema":"customers(customer_id, name, city)\norders(order_id, customer_id, order_date, total)\norder_items(order_id, product_id, qty, price)\nproducts(product_id, name, category, price)","reference_sql":"SELECT c.city, SUM(o.total) AS revenue\nFROM orders o\nJOIN customers c ON c.customer_id = o.customer_id\nGROUP BY c.city\nORDER BY revenue DESC;","required_keywords":["JOIN","GROUP BY","SUM"],"required_tables":["orders","customers"]}',
  'JOIN + GROUP BY + aggregate.', 'easy'),
 ('SQL - Online Store Database', 2, 'Loyal customers',
  '{"question":"Which customers placed more than 3 orders?","schema":"customers(customer_id, name, city)\norders(order_id, customer_id, order_date, total)\norder_items(order_id, product_id, qty, price)\nproducts(product_id, name, category, price)","reference_sql":"SELECT c.name, COUNT(*) AS order_count\nFROM customers c\nJOIN orders o ON o.customer_id = c.customer_id\nGROUP BY c.name\nHAVING COUNT(*) > 3;","required_keywords":["JOIN","GROUP BY","HAVING","COUNT"],"required_tables":["customers","orders"]}',
  'Needs HAVING, not WHERE.', 'medium'),
 ('SQL - Online Store Database', 3, 'Products never ordered',
  '{"question":"List the products that have never been ordered.","schema":"customers(customer_id, name, city)\norders(order_id, customer_id, order_date, total)\norder_items(order_id, product_id, qty, price)\nproducts(product_id, name, category, price)","reference_sql":"SELECT p.name\nFROM products p\nLEFT JOIN order_items oi ON oi.product_id = p.product_id\nWHERE oi.product_id IS NULL;","required_keywords":["LEFT JOIN","IS NULL"],"required_tables":["products","order_items"]}',
  'Anti-join with LEFT JOIN / IS NULL.', 'medium'),
 ('SQL - Online Store Database', 4, 'Top 5 products in 2026',
  '{"question":"What are the 5 best-selling products by units sold in 2026?","schema":"customers(customer_id, name, city)\norders(order_id, customer_id, order_date, total)\norder_items(order_id, product_id, qty, price)\nproducts(product_id, name, category, price)","reference_sql":"SELECT p.name, SUM(oi.qty) AS units\nFROM order_items oi\nJOIN products p ON p.product_id = oi.product_id\nJOIN orders o ON o.order_id = oi.order_id\nWHERE o.order_date >= ''2026-01-01''\nGROUP BY p.name\nORDER BY units DESC\nLIMIT 5;","required_keywords":["JOIN","WHERE","GROUP BY","ORDER BY","LIMIT"],"required_tables":["order_items","products","orders"]}',
  'Three tables, filter, sort and limit.', 'hard'),
 -- SQL - University Database
 ('SQL - University Database', 1, 'Students per major',
  '{"question":"How many students are there in each major, largest first?","schema":"students(student_id, name, major)\ncourses(course_id, title, credits, dept)\nenrollments(student_id, course_id, semester, grade)\ninstructors(instructor_id, name, dept)\nteaches(instructor_id, course_id, semester)","reference_sql":"SELECT major, COUNT(*) AS students\nFROM students\nGROUP BY major\nORDER BY students DESC;","required_keywords":["GROUP BY","COUNT"],"required_tables":["students"]}',
  NULL, 'easy'),
 ('SQL - University Database', 2, 'Average grade per course',
  '{"question":"What is the average grade of each course, by course title?","schema":"students(student_id, name, major)\ncourses(course_id, title, credits, dept)\nenrollments(student_id, course_id, semester, grade)\ninstructors(instructor_id, name, dept)\nteaches(instructor_id, course_id, semester)","reference_sql":"SELECT c.title, ROUND(AVG(e.grade), 2) AS avg_grade\nFROM enrollments e\nJOIN courses c ON c.course_id = e.course_id\nGROUP BY c.title;","required_keywords":["JOIN","GROUP BY","AVG"],"required_tables":["enrollments","courses"]}',
  NULL, 'easy'),
 ('SQL - University Database', 3, 'Overloaded students',
  '{"question":"Which students take more than 15 credits in Fall 2026?","schema":"students(student_id, name, major)\ncourses(course_id, title, credits, dept)\nenrollments(student_id, course_id, semester, grade)\ninstructors(instructor_id, name, dept)\nteaches(instructor_id, course_id, semester)","reference_sql":"SELECT s.name, SUM(c.credits) AS credits\nFROM students s\nJOIN enrollments e ON e.student_id = s.student_id\nJOIN courses c ON c.course_id = e.course_id\nWHERE e.semester = ''Fall 2026''\nGROUP BY s.name\nHAVING SUM(c.credits) > 15;","required_keywords":["JOIN","WHERE","GROUP BY","HAVING","SUM"],"required_tables":["students","enrollments","courses"]}',
  'WHERE filters rows, HAVING filters groups.', 'hard'),
 ('SQL - University Database', 4, 'Instructors outside their department',
  '{"question":"Which instructors teach a course from a department other than their own?","schema":"students(student_id, name, major)\ncourses(course_id, title, credits, dept)\nenrollments(student_id, course_id, semester, grade)\ninstructors(instructor_id, name, dept)\nteaches(instructor_id, course_id, semester)","reference_sql":"SELECT DISTINCT i.name\nFROM instructors i\nJOIN teaches t ON t.instructor_id = i.instructor_id\nJOIN courses c ON c.course_id = t.course_id\nWHERE c.dept <> i.dept;","required_keywords":["DISTINCT","JOIN","WHERE"],"required_tables":["instructors","teaches","courses"]}',
  NULL, 'medium'),
 -- Sentiment - App Store Reviews
 ('Sentiment - App Store Reviews', 1, 'Fitness app update',
  '{"product":"FitTrack app","review":"Love the new sleep tracking, and the battery drain is finally fixed. Five stars.","expected_label":"positive","aspects":["sleep tracking","battery"]}',
  NULL, 'easy'),
 ('Sentiment - App Store Reviews', 2, 'Wallet crashes',
  '{"product":"PayQuick wallet","review":"The app crashes every time I try to send money, and support never answers.","expected_label":"negative","aspects":["crashes","support"]}',
  NULL, 'easy'),
 ('Sentiment - App Store Reviews', 3, 'Plain notes app',
  '{"product":"NoteNest","review":"It does what it says. Syncing is okay and the design is plain.","expected_label":"neutral","aspects":["syncing","design"]}',
  'Neutral is the hardest label.', 'hard'),
 ('Sentiment - App Store Reviews', 4, 'Ride app fare',
  '{"product":"RideNow","review":"The driver arrived fast, but the fare was double the estimate. Not using it again.","expected_label":"negative","aspects":["driver","fare"]}',
  'Mixed review that ends negative.', 'medium'),
 -- Sentiment - Restaurant Reviews
 ('Sentiment - Restaurant Reviews', 1, 'Great biryani',
  '{"product":"Spice Route","review":"The biryani was amazing and the staff were so welcoming.","expected_label":"positive","aspects":["biryani","staff"]}',
  NULL, 'easy'),
 ('Sentiment - Restaurant Reviews', 2, 'Slow burger order',
  '{"product":"Burger Barn","review":"Cold fries, a 45 minute wait, and the order was wrong.","expected_label":"negative","aspects":["fries","order"]}',
  NULL, 'easy'),
 ('Sentiment - Restaurant Reviews', 3, 'Average cafe',
  '{"product":"Cafe Lumen","review":"The coffee was fine, nothing special. Prices are about average.","expected_label":"neutral","aspects":["coffee","prices"]}',
  NULL, 'hard'),
 ('Sentiment - Restaurant Reviews', 4, 'Pricey but worth it',
  '{"product":"Sushi Zen","review":"Fresh fish and beautiful plating. A bit pricey, but worth it.","expected_label":"positive","aspects":["fish","plating"]}',
  'Mixed review that ends positive.', 'medium'),
 -- Product Descriptions - Electronics
 ('Product Descriptions - Electronics', 1, 'Wireless earbuds',
  '{"product_name":"Volt X2 Wireless Earbuds","features":["30-hour battery life","active noise cancelling","water resistant for workouts"],"audience":"commuters and gym-goers","max_words":70}',
  NULL, 'easy'),
 ('Product Descriptions - Electronics', 2, '4K webcam',
  '{"product_name":"Lumio 4K Webcam","features":["4K video at 30 frames per second","built-in ring light","two noise-reducing microphones"],"audience":"remote workers","max_words":70}',
  NULL, 'medium'),
 ('Product Descriptions - Electronics', 3, 'Power bank',
  '{"product_name":"PowerCube 20000 Power Bank","features":["20000 mAh capacity","charges three devices at once","fast charging over USB-C"],"audience":"travelers","max_words":60}',
  NULL, 'easy'),
 ('Product Descriptions - Electronics', 4, 'Kids tablet',
  '{"product_name":"Pixel Kid Tablet","features":["shock-proof case","parental controls","10-hour battery"],"audience":"parents of young children","max_words":70}',
  'Parents care about safety: no hype.', 'hard'),
 -- Product Descriptions - Home & Kitchen
 ('Product Descriptions - Home & Kitchen', 1, 'Pour-over kettle',
  '{"product_name":"BrewMate Pour-Over Kettle","features":["gooseneck spout for precise pouring","temperature control from 40 to 100 degrees","keeps water warm for 30 minutes"],"audience":"home coffee lovers","max_words":70}',
  NULL, 'medium'),
 ('Product Descriptions - Home & Kitchen', 2, 'Air fryer',
  '{"product_name":"AirChef 5L Air Fryer","features":["cooks with 80% less oil","eight preset programs","dishwasher-safe basket"],"audience":"busy families","max_words":70}',
  NULL, 'easy'),
 ('Product Descriptions - Home & Kitchen', 3, 'Weighted blanket',
  '{"product_name":"CalmNest Weighted Blanket","features":["breathable bamboo cover","even glass-bead filling","machine washable"],"audience":"light sleepers","max_words":60}',
  NULL, 'medium'),
 ('Product Descriptions - Home & Kitchen', 4, 'Glass containers',
  '{"product_name":"FreshKeep Glass Containers","features":["leak-proof locking lids","oven and microwave safe","set of ten sizes"],"audience":"meal preppers","max_words":60}',
  NULL, 'easy')
) AS v(bench, n, title, payload, notes, diff)
JOIN benchmarks b ON b.name = v.bench
ON CONFLICT (benchmark_id, case_number) DO NOTHING;
