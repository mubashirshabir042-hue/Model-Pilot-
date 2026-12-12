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
    g = kit_for("Product Description", "Write a short product description.")
    assert g.key == "generic"
    assert "Product Description" in g.build_prompt({"product": "lamp"})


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
