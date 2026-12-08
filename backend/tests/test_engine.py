"""Unit tests for the evaluation logic (no database needed):  pytest -q"""
import pytest

from app.engine.adapters import SimulatedAdapter
from app.engine.recommender import explain, normalize_weights, rank_agents
from app.engine.scorer import score_email

PAYLOAD = {"prospect_name": "Amna Khalid", "title": "CFO", "company": "LedgerLoop", "industry": "Fintech",
           "company_size": 120, "pain_point": "month-end close takes 9 days",
           "product": "CloseFast automated reconciliation", "sender_name": "Saad", "goal": "book a 15-minute demo"}
CRITERIA = [
    {"criterion_id": 1, "name": "Personalization", "min_score": 0, "max_score": 10, "scoring_method": "auto"},
    {"criterion_id": 2, "name": "Clarity", "min_score": 0, "max_score": 10, "scoring_method": "auto"},
    {"criterion_id": 3, "name": "Call to Action", "min_score": 0, "max_score": 10, "scoring_method": "auto"},
    {"criterion_id": 4, "name": "Professional Tone", "min_score": 0, "max_score": 10, "scoring_method": "auto"},
    {"criterion_id": 5, "name": "Conciseness", "min_score": 0, "max_score": 10, "scoring_method": "auto"},
]

GOOD = """Hi Amna,

I noticed LedgerLoop is growing fast in fintech, and finance teams your size often tell us that the month-end close takes 9 days. CloseFast automated reconciliation removes the manual matching work, so most teams close in three days within the first month. It connects to your existing ledger in an afternoon and needs no engineering help. As CFO, you would get a live view of every unreconciled item instead of chasing spreadsheets at the end of each month. Would you be open to a 15-minute demo this Tuesday or Wednesday?

Best,
Saad"""

BAD = """Hello there,

Many companies like yours struggle with efficiency and growth. This is a limited time offer!!! ACT NOW and don't miss out! Let me know if interested.

Best,
Saad"""


def test_good_email_beats_bad_email_on_every_criterion():
    good, bad = score_email(GOOD, PAYLOAD, CRITERIA), score_email(BAD, PAYLOAD, CRITERIA)
    for cid in good:
        assert good[cid] >= bad[cid], f"criterion {cid}"
    assert good[1] >= 9 and bad[1] <= 2          # personalization
    assert good[3] == 10 and bad[3] == 0         # CTA
    assert bad[4] < 5                            # spammy tone


def test_scores_respect_custom_scale():
    crit = [{**CRITERIA[0], "min_score": 1, "max_score": 5}]
    s = score_email(GOOD, PAYLOAD, crit)[1]
    assert 1 <= s <= 5


def test_human_only_criteria_are_not_auto_scored():
    crit = [{**CRITERIA[0], "scoring_method": "human"}]
    assert score_email(GOOD, PAYLOAD, crit) == {}


def test_simulator_is_deterministic_and_profile_driven():
    def version(vid, level):
        return {"version_id": vid, "adapter_type": "simulated", "config": {"profile": {
            "personalization": level, "structure": level, "cta": level, "tone": level, "brevity": level,
            "latency_ms": [100, 200], "failure_rate": 0}}}

    meta = {"test_case_id": 1, "case_number": 1, "difficulty": "easy", "attempt": 1, "run_seed": 7}
    a1 = SimulatedAdapter(version(1, 0.95), 30).generate(PAYLOAD, meta)
    a2 = SimulatedAdapter(version(1, 0.95), 30).generate(PAYLOAD, meta)
    assert a1.text == a2.text  # same seed -> same output

    def avg_quality(level):
        total = 0
        for case in range(1, 31):
            out = SimulatedAdapter(version(2, level), 30).generate(PAYLOAD, {**meta, "test_case_id": case})
            total += sum(score_email(out.text, PAYLOAD, CRITERIA).values())
        return total / 30

    assert avg_quality(0.9) > avg_quality(0.2) + 10


def _row(vid, name, q, c, l, s, quality):
    return {"version_id": vid, "display_name": name, "norm_quality": q, "norm_cost": c, "norm_latency": l,
            "norm_success": s, "avg_quality": quality, "avg_cost_usd": 0.01 * (2 - c),
            "avg_latency_ms": 1000 * (2 - l), "success_rate": s}


ROWS = [_row(1, "Cheap", 0.5, 1.0, 1.0, 0.9, 5.0), _row(2, "Premium", 0.9, 0.0, 0.0, 1.0, 9.0)]


def test_priorities_change_the_winner():
    assert rank_agents(ROWS, {"quality": 1, "cost": 0, "latency": 0, "success": 0})[0].display_name == "Premium"
    assert rank_agents(ROWS, {"quality": 0, "cost": 1, "latency": 0, "success": 0})[0].display_name == "Cheap"


def test_weights_are_normalized_to_one():
    w = normalize_weights({"quality": 3, "cost": 1, "latency": 1, "success": 1})
    assert abs(sum(w.values()) - 1) < 1e-9 and abs(w["quality"] - 0.5) < 0.002


def test_explanation_names_winner_and_tradeoffs():
    w = {"quality": 0.7, "cost": 0.1, "latency": 0.1, "success": 0.1}
    text = explain(rank_agents(ROWS, w), w)
    assert text.startswith("Premium is recommended") and "Cheap" in text and "more expensive" in text


def test_needs_two_agents():
    with pytest.raises(ValueError):
        rank_agents(ROWS[:1], {"quality": 1})
