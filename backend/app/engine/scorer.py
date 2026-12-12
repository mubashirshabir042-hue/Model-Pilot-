"""Automatic, rule-based quality scoring (0-10 per criterion).

This file holds the shared scoring loop and the cold-email rules. Rules for the
other task categories live in task_kits.py.

Rules are deliberately simple and transparent so a reviewer can verify every
score by reading the email. Scores can later be overridden by a human
(quality_scores.scored_by = 'human').
"""
from __future__ import annotations

import re
from typing import Any

SPAM_WORDS = ["act now", "guaranteed", "limited time", "100% free", "don't miss out", "click here"]
CTA_VERBS = ["demo", "call", "chat", "meet", "pilot", "visit", "case study", "schedule"]
SPECIFIC_TIME = ["minute", "monday", "tuesday", "wednesday", "thursday", "friday", "this week", "next week"]
STOP_WORDS = {"the", "a", "an", "of", "from", "for", "to", "and", "in", "on", "after", "than",
              "this", "is", "are", "takes", "under", "above", "poor", "with"}


def _clamp(x: float) -> float:
    return round(max(0.0, min(10.0, x)), 1)


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9%'-]+", text)


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if _words(s)]


def body_of(email: str) -> str:
    """Strip greeting line and sign-off so only the body is measured."""
    lines = [ln for ln in email.strip().splitlines() if ln.strip()]
    if lines and lines[0].lower().startswith(("hi ", "hello", "dear", "hey")):
        lines = lines[1:]
    if len(lines) >= 2 and lines[-2].lower().rstrip(",") in {"best", "regards", "thanks", "cheers"}:
        lines = lines[:-2]
    return " ".join(lines)


def score_personalization(email: str, d: dict[str, Any]) -> float:
    low = email.lower()
    s = 0.0
    if d.get("prospect_name", "").split()[0].lower() in low:
        s += 3
    if d.get("company", "").lower() in low:
        s += 3
    pain_terms = [w.lower() for w in _words(d.get("pain_point", "")) if w.lower() not in STOP_WORDS]
    if pain_terms:
        s += 4 * sum(1 for w in pain_terms if w in low) / len(pain_terms)
    return _clamp(s)


def score_clarity(email: str, d: dict[str, Any]) -> float:
    sents = _sentences(body_of(email))
    if not sents:
        return 0.0
    avg_len = sum(len(_words(s)) for s in sents) / len(sents)
    s = 10.0 if avg_len <= 18 else 10 - (avg_len - 18) * (7 / 22)
    product = d.get("product", "").split()[0].lower()
    if product and product not in email.lower():
        s -= 2
    return _clamp(s)


def score_cta(email: str, d: dict[str, Any]) -> float:
    tail = " ".join(_sentences(body_of(email))[-2:]).lower()
    s = 0.0
    if "?" in tail:
        s += 4
    if any(t in tail for t in SPECIFIC_TIME):
        s += 3
    if any(v in tail for v in CTA_VERBS):
        s += 3
    if "let me know" in tail:
        s -= 2
    return _clamp(s)


def score_tone(email: str, d: dict[str, Any]) -> float:
    low = email.lower()
    s = 10.0
    s -= 2.5 * sum(1 for w in SPAM_WORDS if w in low)
    s -= max(0, email.count("!") - 1)
    known = {w.upper() for w in _words(" ".join(str(v) for v in d.values()))}
    shouting = [w for w in _words(email) if len(w) >= 4 and w.isupper() and w not in known]
    if shouting:
        s -= 2
    return _clamp(s)


def score_conciseness(email: str, d: dict[str, Any]) -> float:
    n = len(_words(body_of(email)))
    if 60 <= n <= 150:
        return 10.0
    if n < 60:
        return _clamp(10 - (60 - n) / 6)
    return _clamp(10 - (n - 150) / 15)


RULES = {
    "personalization": score_personalization,
    "clarity": score_clarity,
    "call to action": score_cta,
    "professional tone": score_tone,
    "conciseness": score_conciseness,
}


def score_output(text: str, payload: dict[str, Any], criteria: list[dict[str, Any]],
                 rules: dict[str, Any]) -> dict[int, float]:
    """Return {criterion_id: score} rescaled to each criterion's own min/max.

    Criteria without a rule (e.g. human-only criteria) are left unscored.
    """
    out: dict[int, float] = {}
    for c in criteria:
        if c.get("scoring_method") == "human":
            continue
        rule = rules.get(c["name"].strip().lower())
        if rule is None:
            continue
        raw = rule(text, payload)  # 0..10
        lo, hi = float(c["min_score"]), float(c["max_score"])
        out[c["criterion_id"]] = round(lo + (hi - lo) * raw / 10, 2)
    return out


def score_email(email: str, payload: dict[str, Any], criteria: list[dict[str, Any]]) -> dict[int, float]:
    return score_output(email, payload, criteria, RULES)
