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


# --- More cold-email rules -------------------------------------------------
JARGON = ["synergy", "leverage", "cutting-edge", "best-in-class", "world-class", "innovative", "innovation",
          "seamless", "robust", "holistic", "paradigm", "disrupt", "stakeholders", "roadmap", "end-to-end",
          "next-generation", "game-changer", "circle back", "touch base"]
BENEFIT_WORDS = ["save", "saves", "cut", "cuts", "reduce", "reduces", "faster", "increase", "increases", "fix",
                 "fixes", "lower", "boost", "grow", "within", "less time", "hours", "days", "weeks", "%"]
SIGN_OFFS = ("best", "regards", "best regards", "kind regards", "thanks", "thank you", "cheers", "sincerely")


def _lines(email: str) -> list[str]:
    return [ln.strip() for ln in email.strip().splitlines() if ln.strip()]


def score_greeting_signoff(email: str, d: dict[str, Any]) -> float:
    """5 points for greeting the prospect by first name, 5 for a sign-off with the sender's name."""
    lines = _lines(email)
    if not lines:
        return 0.0
    first = (d.get("prospect_name") or " ").split()[0].lower()
    s = 0.0
    opening = lines[0].lower()
    if opening.startswith(("hi ", "hello", "dear", "hey", "good morning", "good afternoon")):
        s += 5 if first and first in opening else 2
    sender = (d.get("sender_name") or "").lower()
    tail = [ln.lower().rstrip(",.!") for ln in lines[-3:]]
    if any(t in SIGN_OFFS or t.startswith(SIGN_OFFS) for t in tail):
        s += 2
        if sender and any(sender in t for t in tail):
            s += 3
    return _clamp(s)


def score_value_proposition(email: str, d: dict[str, Any]) -> float:
    """Names the product, ties it to the prospect's problem and promises a concrete benefit."""
    low = body_of(email).lower()
    s = 0.0
    product = (d.get("product") or "").split()
    if product and product[0].lower() in low:
        s += 3
    pain_terms = [w.lower() for w in _words(d.get("pain_point", "")) if w.lower() not in STOP_WORDS]
    if pain_terms and sum(1 for w in pain_terms if w in low) / len(pain_terms) >= 0.5:
        s += 3
    if any(re.search(rf"(?<![a-z]){re.escape(b)}(?![a-z])", low) for b in BENEFIT_WORDS):
        s += 2
    if re.search(r"\d", low):
        s += 2
    return _clamp(s)


def score_role_relevance(email: str, d: dict[str, Any]) -> float:
    """Speaks to the prospect's job, industry and team size, not a generic company."""
    low = email.lower()
    s = 0.0
    title = (d.get("title") or "").lower()
    if title and (title in low or any(w in low for w in content_terms_simple(title))):
        s += 4
    if (d.get("industry") or "").lower() in low:
        s += 3
    if any(k in low for k in ("team", "teams your size", "people", "employees", "staff", "growing", "startup",
                              "clinic", "plant", "company your size")):
        s += 3
    return _clamp(s)


def content_terms_simple(phrase: str) -> list[str]:
    return [w.lower() for w in _words(phrase) if len(w) > 2 and w.lower() not in STOP_WORDS]


def score_customer_focus(email: str, d: dict[str, Any]) -> float:
    """Talks about the reader ("you/your") more than about the sender ("we/our/I")."""
    words = [w.lower() for w in _words(body_of(email))]
    you = sum(1 for w in words if w in ("you", "your", "you're", "yours"))
    we = sum(1 for w in words if w in ("we", "our", "us", "i", "i'm", "we're", "my"))
    if you + we == 0:
        return 5.0
    return _clamp(10 * you / (you + we) * 1.6)


def score_jargon_free(email: str, d: dict[str, Any]) -> float:
    """Plain words: -2.5 for every buzzword such as "synergy" or "best-in-class"."""
    low = email.lower()
    return _clamp(10 - 2.5 * sum(1 for j in JARGON if j in low))


def score_single_ask(email: str, d: dict[str, Any]) -> float:
    """Exactly one request: several questions or asks confuse the reader."""
    sents = _sentences(body_of(email))
    asks = [x for x in sents if "?" in x or "let me know" in x.lower()
            or any(v in x.lower() for v in ("schedule", "book a", "sign up", "reply"))]
    if len(asks) == 1:
        return 10.0
    if not asks:
        return 2.0
    return _clamp(10 - 3 * (len(asks) - 1))


RULES = {
    "personalization": score_personalization,
    "clarity": score_clarity,
    "call to action": score_cta,
    "professional tone": score_tone,
    "conciseness": score_conciseness,
    "greeting & sign-off": score_greeting_signoff,
    "value proposition": score_value_proposition,
    "role relevance": score_role_relevance,
    "customer focus": score_customer_focus,
    "jargon-free": score_jargon_free,
    "one clear ask": score_single_ask,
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
