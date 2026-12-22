"""Unit tests for the per-task kits (no database needed):  pytest -q"""
from app.engine.adapters import SimulatedAdapter
from app.engine.task_kits import COLD_EMAIL, SUMMARIZATION, SUPPORT_REPLY, kit_for


def crit(*names):
    return [{"criterion_id": i, "name": n, "min_score": 0, "max_score": 10, "scoring_method": "auto"}
            for i, n in enumerate(names, 1)]


DOC = {"title": "Q3", "max_words": 40,
       "document": "Revenue was 4.2 million dollars, up 18%. The payroll module signed 35 new customers.",
       "key_points": ["revenue of 4.2 million dollars, up 18%", "payroll module signed 35 new customers"]}

TICKET = {"customer_name": "Ayesha Malik", "company": "UrbanThread", "product": "winter jacket",
          "order_id": "UT-48213", "issue": "Order is late.", "issue_summary": "the late delivery",
          "sentiment": "frustrated", "agent_name": "Sana",
          "resolution_steps": ["ship a replacement by express courier today", "refund the delivery fee"]}


def test_kit_lookup_and_generic_fallback():
    assert kit_for("Cold Email Generation") is COLD_EMAIL
    assert kit_for("text summarization") is SUMMARIZATION
    assert kit_for("Support Reply") is SUPPORT_REPLY
    assert kit_for("SQL Query Generation").key == "sql_generation"
    assert kit_for("Review Sentiment Classification").key == "sentiment"
    assert kit_for("Product Description").key == "product_description"
    g = kit_for("Translation", "Translate the text into French.")
    assert g.key == "generic"
    assert "Translation" in g.build_prompt({"text": "hello"})


def test_summary_scores_reward_coverage_and_punish_invented_facts():
    c = crit("Coverage", "Faithfulness", "Conciseness", "Readability")
    good = "Revenue was 4.2 million dollars, up 18%. The payroll module signed 35 new customers."
    bad = "The company did fine. Experts agree profit will rise 50% by 2030."
    g, b = SUMMARIZATION.score(good, DOC, c), SUMMARIZATION.score(bad, DOC, c)
    assert g[1] == 10 and b[1] == 0          # coverage
    assert g[2] == 10 and b[2] == 0          # faithfulness: invented numbers + hype
    assert sum(g.values()) > sum(b.values())


def test_support_scores_reward_empathy_resolution_and_names():
    c = crit("Empathy", "Resolution", "Personalization", "Professional Tone", "Conciseness")
    good = ("Hi Ayesha,\n\nI'm sorry about the late delivery of order UT-48213, and I understand how "
            "frustrating that is. We will ship a replacement winter jacket by express courier today, and we "
            "will refund the delivery fee straight away. You will get a tracking link by email within the "
            "hour. Thank you for your patience, and reply here if anything else comes up.\n\nBest,\nSana")
    bad = "Dear customer,\n\nThis is not our problem!!! Check the FAQ.\n\nBest,\nSana"
    g, b = SUPPORT_REPLY.score(good, TICKET, c), SUPPORT_REPLY.score(bad, TICKET, c)
    for cid in g:
        assert g[cid] >= b[cid], cid
    assert g[2] == 10 and g[3] == 10         # resolution, personalization
    assert g[4] == 10                        # order id in caps is not "shouting"


def test_simulated_agents_follow_profile_for_every_task():
    for kit, payload, traits, names in [
        (SUMMARIZATION, DOC, ["coverage", "faithfulness", "brevity", "clarity"],
         ["Coverage", "Faithfulness", "Conciseness", "Readability"]),
        (SUPPORT_REPLY, TICKET, ["empathy", "resolution", "personalization", "tone", "brevity"],
         ["Empathy", "Resolution", "Personalization", "Professional Tone", "Conciseness"]),
        (kit_for("Translation"), {"text": "good morning", "target_language": "Urdu"},
         ["relevance", "brevity", "clarity", "tone"], ["Relevance", "Clarity", "Professional Tone"]),
    ]:
        def avg(level):
            v = {"version_id": 1, "adapter_type": "simulated",
                 "config": {"profile": {**{t: level for t in traits}, "latency_ms": [1, 2], "failure_rate": 0}}}
            total = 0
            for case in range(30):
                out = SimulatedAdapter(v, 30, kit).generate(payload, {"test_case_id": case, "case_number": 1,
                                                                      "difficulty": "easy", "attempt": 1, "run_seed": 3})
                total += sum(kit.score(out.text, payload, crit(*names)).values())
            return total / 30
        assert avg(0.9) > avg(0.2) + 5, kit.key


def test_sql_scores_reward_needed_clauses_and_clean_syntax():
    kit = kit_for("SQL Query Generation")
    c = crit("Correctness", "Valid Syntax", "Readability", "Conciseness")
    d = {"reference_sql": "SELECT c.city, SUM(o.total)\nFROM orders o\nJOIN customers c ON c.id = o.cid\nGROUP BY c.city;",
         "required_keywords": ["JOIN", "GROUP BY", "SUM"], "required_tables": ["orders", "customers"]}
    good = kit.score(d["reference_sql"], d, c)
    bad = kit.score("Here is the query you can use: select city from orders", d, c)
    assert good[1] == 10 and good[2] == 10 and good[3] == 10
    assert bad[1] < 5 and bad[2] < 5 and bad[3] < 5


def test_sentiment_scores_label_reason_and_format():
    kit = kit_for("Review Sentiment Classification")
    c = crit("Accuracy", "Explanation", "Format", "Conciseness")
    d = {"review": "Battery died fast.", "expected_label": "negative", "aspects": ["battery"]}
    good = kit.score("Label: negative\nReason: The battery dies too fast.", d, c)
    wrong = kit.score("I think it is positive overall.", d, c)
    assert good == {1: 10.0, 2: 10.0, 3: 10.0, 4: 10.0}
    assert wrong[1] == 0 and wrong[3] < 5


def test_product_description_rewards_features_and_punishes_hard_sell():
    kit = kit_for("Product Description")
    c = crit("Feature Coverage", "Audience Fit", "Professional Tone", "Conciseness")
    d = {"product_name": "Volt X2", "features": ["30-hour battery life", "noise cancelling"],
         "audience": "commuters", "max_words": 60}
    good = kit.score("Meet the Volt X2, made for commuters. It offers 30-hour battery life and noise "
                     "cancelling, so your trip stays quiet.", d, c)
    hype = kit.score("The best in the world, buy now!!! UNBEATABLE.", d, c)
    assert good[1] == 10 and good[2] == 10 and good[3] == 10
    assert hype[1] == 0 and hype[3] < 5


def test_extra_cold_email_rules_separate_good_and_bad_emails():
    kit = kit_for("Cold Email Generation")
    c = crit("Greeting & Sign-Off", "Value Proposition", "Role Relevance", "Customer Focus",
             "Jargon-Free", "One Clear Ask")
    d = {"prospect_name": "Amna Khalid", "title": "CFO", "company": "LedgerLoop", "industry": "Fintech",
         "pain_point": "month-end close takes 9 days", "product": "CloseFast automated reconciliation",
         "sender_name": "Saad"}
    good = ("Hi Amna,\n\nA 9-day month-end close keeps your finance team at LedgerLoop busy for weeks. "
            "As CFO of a growing fintech, you feel that most. CloseFast automates reconciliation, so teams "
            "like yours cut the close to 3 days. Would you be open to a 15-minute demo on Tuesday?\n\nBest,\nSaad")
    bad = ("Hello there,\n\nWe are an innovative, best-in-class company and we leverage synergy across our "
           "end-to-end platform. Can we talk? Can I send a deck? Would you like a demo?\n\nThanks")
    g, b = kit.score(good, d, c), kit.score(bad, d, c)
    assert all(v >= 9 for v in g.values()), g
    assert all(b[i] < g[i] for i in g), (g, b)
