-- =====================================================================
-- ModelPilot : more scoring rules for cold emails
-- Adds six auto-scored criteria to every non-draft Cold Email benchmark
-- and re-balances the weights so they still sum to 1.0.
-- Safe to run more than once (ON CONFLICT ... DO UPDATE).
-- =====================================================================
SET search_path TO modelpilot, public;

INSERT INTO evaluation_criteria (benchmark_id, name, description, weight, min_score, max_score, scoring_method)
SELECT b.benchmark_id, c.name, c.descr, c.w, 0, 10, 'auto'
FROM benchmarks b
JOIN tasks t ON t.task_id = b.task_id AND t.name = 'Cold Email Generation'
CROSS JOIN (VALUES
 ('Personalization',     'Mentions the prospect, company and their specific pain point.',          0.15),
 ('Clarity',             'Readable sentences and the product is named.',                           0.10),
 ('Call to Action',      'Ends with one specific, low-friction next step.',                        0.15),
 ('Professional Tone',   'Polite, no spam words, no excessive punctuation or caps.',               0.10),
 ('Conciseness',         'Body between 60 and 150 words.',                                         0.08),
 ('Greeting & Sign-Off', 'Greets the prospect by first name and signs off with the sender''s name.', 0.05),
 ('Value Proposition',   'Names the product, links it to the pain point, promises a concrete result.', 0.12),
 ('Role Relevance',      'Speaks to the prospect''s job title, industry and team.',                0.07),
 ('Customer Focus',      'Talks about "you/your" more than "we/our/I".',                           0.08),
 ('Jargon-Free',         'No buzzwords such as synergy, leverage or best-in-class.',               0.05),
 ('One Clear Ask',       'Makes exactly one request, not several.',                                0.05)
) AS c(name, descr, w)
WHERE b.status <> 'draft'
ON CONFLICT (benchmark_id, name) DO UPDATE
    SET weight = EXCLUDED.weight, description = EXCLUDED.description;
