"""Task kits: everything the engine needs to know about ONE kind of task.

The database is task-agnostic (tasks, JSONB test inputs, criteria as rows). What differs
between task categories lives here, one TaskKit per category:

* build_prompt(payload) -> the identical instruction every agent receives
* system                -> system prompt for live LLM agents
* rules                 -> {criterion name (lower case): scoring function -> 0..10}
* simulate(payload, profile, rng) -> output of a deterministic demo agent
* input_template        -> example JSON input shown in the UI for new test cases

kit_for(task_name, description) picks the kit for a task. Any task without a dedicated kit
gets the GENERIC kit, so agents of every category can be benchmarked and compared.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .scorer import (RULES as EMAIL_RULES, SPAM_WORDS, STOP_WORDS, _clamp, _sentences, _words, body_of,
                     score_output)

Rule = Callable[[str, dict[str, Any]], float]


@dataclass(frozen=True)
class TaskKit:
    key: str
    build_prompt: Callable[[dict[str, Any]], str]
    system: str
    rules: dict[str, Rule]
    simulate: Callable[[dict[str, Any], dict[str, Any], random.Random], str]
    input_template: dict[str, Any] = field(default_factory=dict)

    def score(self, text: str, payload: dict[str, Any], criteria: list[dict[str, Any]]) -> dict[int, float]:
        return score_output(text, payload, criteria, self.rules)

    @property
    def auto_criteria(self) -> list[str]:
        return [name.title() for name in self.rules]


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
def content_terms(text: str) -> list[str]:
    """Lower-case words that carry meaning (no stop words, no 1-2 letter words unless digits)."""
    return [w.lower() for w in _words(text)
            if w.lower() not in STOP_WORDS and (len(w) > 2 or any(ch.isdigit() for ch in w))]


def coverage(text: str, phrase: str) -> float:
    """Share of the phrase's content words that appear in the text (0..1)."""
    terms = set(content_terms(phrase))
    if not terms:
        return 1.0
    have = {w.lower() for w in _words(text)}
    return len(terms & have) / len(terms)


def points_covered(text: str, points: list[str], threshold: float = 0.6) -> float:
    """0..10: how many of the listed points the text covers."""
    if not points:
        return 10.0
    hit = sum(1 for p in points if coverage(text, p) >= threshold)
    return _clamp(10 * hit / len(points))


def readability(text: str, d: dict[str, Any] | None = None) -> float:
    sents = _sentences(body_of(text))
    if not sents:
        return 0.0
    avg_len = sum(len(_words(s)) for s in sents) / len(sents)
    return _clamp(10.0 if avg_len <= 20 else 10 - (avg_len - 20) * (7 / 20))


def length_fit(n: int, lo: int, hi: int) -> float:
    """10 inside [lo, hi], falling off linearly outside."""
    if lo <= n <= hi:
        return 10.0
    if n < lo:
        return _clamp(10 - (lo - n) / max(1, lo) * 10)
    return _clamp(10 - (n - hi) / max(1, hi) * 20)


def polite_tone(text: str, d: dict[str, Any] | None = None, extra_bad: tuple[str, ...] = ()) -> float:
    """Penalize spam/blame phrases, extra exclamation marks and SHOUTING.

    Upper-case words that come from the input (order IDs, codes, acronyms) are not shouting.
    """
    low = text.lower()
    s = 10.0
    s -= 2.5 * sum(1 for w in SPAM_WORDS + list(extra_bad) if w in low)
    s -= max(0, text.count("!") - 1)
    known = {w.upper() for w in _words(json.dumps(d or {}))}
    if any(len(w) >= 4 and w.isupper() and w not in known for w in _words(text)):
        s -= 2
    return _clamp(s)


def sentence(s: str) -> str:
    s = s.strip().rstrip(".")
    return s[:1].upper() + s[1:] + "."


PADDING = ("In addition to the points above, there is a considerable amount of further background, "
           "history and supporting context that may also be relevant, and which could be explored in "
           "much more detail at a later stage if that turns out to be useful for everyone involved.")


def _hit(p: dict[str, Any], rng: random.Random) -> Callable[[str], bool]:
    return lambda trait: rng.random() < p.get(trait, 0.5)


# ---------------------------------------------------------------------------
# 1. Cold email generation
# ---------------------------------------------------------------------------
SPAM_PHRASES = ["ACT NOW", "guaranteed results", "limited time offer", "100% free"]


def email_prompt(payload: dict[str, Any]) -> str:
    return (
        "Write a B2B cold email (plain text, 60-150 words, no subject line).\n"
        f"Prospect: {payload.get('prospect_name')} ({payload.get('title')}) at "
        f"{payload.get('company')}, a {payload.get('company_size')}-person "
        f"{payload.get('industry')} company.\n"
        f"Their pain point: {payload.get('pain_point')}.\n"
        f"Our product: {payload.get('product')}.\n"
        f"Sender: {payload.get('sender_name')}. Goal: {payload.get('goal')}.\n"
        "Greet the prospect by first name and sign off with the sender's name.\n"
        "Write about their problem (use \"you\"), avoid buzzwords, and end with exactly one "
        "clear call to action."
    )


def simulate_email(d: dict[str, Any], p: dict[str, Any], rng: random.Random) -> str:
    """Builds a realistic email whose quality follows the agent's profile.

    Each trait in the profile (0..1) is the probability that the agent does the
    "right thing" for that criterion, so better profiles produce better emails on
    average, yet individual outputs still vary between runs.
    """
    style = p.get("style", "template")
    hit = _hit(p, rng)

    first = d["prospect_name"].split()[0]
    greeting = f"Hi {first}," if hit("personalization") else "Hello there,"

    parts: list[str] = []
    if hit("personalization"):
        parts.append(f"I noticed {d['company']} is growing fast in {d['industry'].lower()}, "
                     f"and teams your size often tell us that {d['pain_point']}.")
    else:
        parts.append("Many companies like yours struggle with efficiency and growth.")

    if hit("structure"):
        parts.append(f"{d['product']} fixes exactly that by automating the slow, manual steps.")
        parts.append("Most customers see results within the first month.")
    else:
        parts.append(f"We have built {d['product']}, which is a platform that, among many other "
                     "capabilities and features that our customers across numerous industries and "
                     "segments really appreciate, helps with a broad range of operational challenges "
                     "that organizations encounter on a daily basis in a modern environment.")

    if not hit("brevity"):
        parts.append("Our company was founded by industry veterans with decades of experience, "
                     "and we have partnered with leading organizations worldwide. We believe in "
                     "innovation, customer success, and long-term relationships, and our roadmap "
                     "includes many exciting capabilities that we would love to walk you through "
                     "in detail when the time is right for your team and your stakeholders.")

    if style == "research" and hit("personalization"):
        parts.append(f"As {d['title']}, you are probably the one feeling this most at {d['company']}.")

    if not hit("tone"):
        parts.append(f"This is a {rng.choice(SPAM_PHRASES)}!!! Don't miss out!")

    goal = d.get("goal", "book a 15-minute demo")
    if hit("cta"):
        cta = {
            "book a 15-minute demo": "Would you be open to a 15-minute demo this Tuesday or Wednesday?",
            "share a case study": "Can I send you a short case study from a similar team this week?",
            "start a free pilot": "Would you like to start a two-week pilot next Monday?",
            "book a site visit": "Could we schedule a 30-minute site visit next week?",
        }.get(goal, "Would you be open to a 15-minute call this week?")
    else:
        cta = "Let me know if interested."
    parts.append(cta)

    sign = f"Best,\n{d.get('sender_name', 'The team')}"
    return f"{greeting}\n\n" + " ".join(parts) + f"\n\n{sign}"


COLD_EMAIL = TaskKit(
    key="cold_email",
    build_prompt=email_prompt,
    system="You are a B2B sales development representative. Reply with the email body only.",
    rules=EMAIL_RULES,
    simulate=simulate_email,
    input_template={"prospect_name": "", "title": "", "company": "", "industry": "", "company_size": 50,
                    "pain_point": "", "product": "", "sender_name": "", "goal": "book a 15-minute demo"},
)


# ---------------------------------------------------------------------------
# 2. Text summarization
#    input: {"title", "document", "key_points": [...], "max_words"}
# ---------------------------------------------------------------------------
HYPE = ("revolutionary", "experts agree", "game-changing", "unprecedented", "everyone knows")
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def summary_prompt(payload: dict[str, Any]) -> str:
    return (
        f"Summarize the document below in at most {payload.get('max_words', 60)} words of plain prose. "
        "Keep only the most important facts and do not add anything that is not in the document.\n\n"
        f"Title: {payload.get('title', '')}\n\nDocument:\n{payload.get('document', '')}"
    )


def score_summary_coverage(text: str, d: dict[str, Any]) -> float:
    return points_covered(text, d.get("key_points", []))


def score_faithfulness(text: str, d: dict[str, Any]) -> float:
    """Penalize numbers the document never mentions and unsupported hype."""
    source_numbers = set(NUMBER.findall(d.get("document", "")))
    invented = [n for n in NUMBER.findall(text) if n not in source_numbers]
    low = text.lower()
    return _clamp(10 - 5 * len(invented) - 5 * sum(1 for h in HYPE if h in low))


def score_summary_length(text: str, d: dict[str, Any]) -> float:
    limit = int(d.get("max_words", 60))
    return length_fit(len(_words(text)), int(limit * 0.4), limit)


def simulate_summary(d: dict[str, Any], p: dict[str, Any], rng: random.Random) -> str:
    hit = _hit(p, rng)
    parts = [sentence(kp) for kp in d.get("key_points", []) if hit("coverage")]
    if len(parts) < len(d.get("key_points", [])):
        parts.append("The document also discusses several other general topics.")
    if not hit("faithfulness"):
        parts.append(rng.choice([
            f"Experts agree results will improve by {rng.randint(30, 90)}% next year.",
            "Analysts call this a revolutionary change for the whole industry.",
            f"The plan is expected to save {rng.randint(2, 9)} million dollars by {rng.randint(2028, 2032)}.",
        ]))
    if not hit("brevity"):
        parts.append(PADDING)
    if not hit("clarity") and len(parts) > 1:
        return ", and ".join(s.rstrip(".")[:1].lower() + s.rstrip(".")[1:] if i else s.rstrip(".")
                             for i, s in enumerate(parts)) + "."
    return " ".join(parts)


SUMMARIZATION = TaskKit(
    key="summarization",
    build_prompt=summary_prompt,
    system="You are a careful analyst. Reply with the summary only.",
    rules={
        "coverage": score_summary_coverage,
        "faithfulness": score_faithfulness,
        "conciseness": score_summary_length,
        "readability": readability,
    },
    simulate=simulate_summary,
    input_template={"title": "", "document": "", "key_points": ["", ""], "max_words": 60},
)


# ---------------------------------------------------------------------------
# 3. Customer-support reply
#    input: {"customer_name", "company", "product", "order_id", "issue", "issue_summary",
#            "sentiment", "resolution_steps": [...], "agent_name"}
# ---------------------------------------------------------------------------
BLAME = ("your fault", "you should have", "not our problem", "calm down", "as already stated")


def support_prompt(payload: dict[str, Any]) -> str:
    steps = "; ".join(payload.get("resolution_steps", []))
    return (
        f"Write a customer-support reply (plain text, 50-160 words) from {payload.get('agent_name')} "
        f"at {payload.get('company')}.\n"
        f"Customer: {payload.get('customer_name')} (sentiment: {payload.get('sentiment', 'neutral')}).\n"
        f"Ticket {payload.get('order_id', '')} about {payload.get('product')}: {payload.get('issue')}\n"
        f"Resolution to offer: {steps}.\n"
        "Acknowledge the problem, explain the fix clearly, and close politely."
    )


def score_empathy(text: str, d: dict[str, Any]) -> float:
    low = text.lower()
    s = 0.0
    if any(w in low for w in ("sorry", "apologi")):
        s += 4
    if any(w in low for w in ("understand", "frustrat", "inconvenien")):
        s += 3
    if "thank" in low:
        s += 3
    return _clamp(s)


def score_resolution(text: str, d: dict[str, Any]) -> float:
    return points_covered(text, d.get("resolution_steps", []))


def score_support_personalization(text: str, d: dict[str, Any]) -> float:
    low = text.lower()
    s = 0.0
    first = (d.get("customer_name") or " ").split()[0].lower()
    if first and first in low:
        s += 4
    if d.get("order_id") and str(d["order_id"]).lower() in low:
        s += 3
    product = (d.get("product") or " ").split()[0].lower()
    if product and product in low:
        s += 3
    return _clamp(s)


def score_support_tone(text: str, d: dict[str, Any]) -> float:
    return polite_tone(text, d, BLAME)


def score_support_length(text: str, d: dict[str, Any]) -> float:
    return length_fit(len(_words(body_of(text))), 50, 160)


def simulate_support(d: dict[str, Any], p: dict[str, Any], rng: random.Random) -> str:
    hit = _hit(p, rng)
    first = d["customer_name"].split()[0]
    greeting = f"Hi {first}," if hit("personalization") else "Dear customer,"

    parts: list[str] = []
    if hit("empathy"):
        parts.append(f"I'm sorry about {d.get('issue_summary', 'this issue')}, and I understand how "
                     "frustrating that must be.")
    else:
        parts.append("We have received your ticket.")
    if hit("personalization"):
        parts.append(f"I have looked into order {d.get('order_id')} for your {d.get('product')}.")
    else:
        parts.append("I have looked into your account.")

    steps = [f"We will {s.strip().rstrip('.')}." for s in d.get("resolution_steps", []) if hit("resolution")]
    parts.extend(steps or ["Please try restarting the app and contact us again if the problem continues."])

    if not hit("tone"):
        parts.append(rng.choice(["As already stated in our FAQ, this is not our problem.",
                                 "You should have read the instructions first!!",
                                 "PLEASE NOTE that we cannot do anything more."]))
    if not hit("brevity"):
        parts.append(PADDING)
    if hit("empathy"):
        parts.append("Thank you for your patience, and just reply here if anything else comes up.")

    return f"{greeting}\n\n" + " ".join(parts) + f"\n\nBest,\n{d.get('agent_name', 'Support')}"


SUPPORT_REPLY = TaskKit(
    key="support_reply",
    build_prompt=support_prompt,
    system="You are a friendly, precise customer-support agent. Reply with the message body only.",
    rules={
        "empathy": score_empathy,
        "resolution": score_resolution,
        "personalization": score_support_personalization,
        "professional tone": score_support_tone,
        "conciseness": score_support_length,
    },
    simulate=simulate_support,
    input_template={"customer_name": "", "company": "", "product": "", "order_id": "", "issue": "",
                    "issue_summary": "", "sentiment": "frustrated", "resolution_steps": [""],
                    "agent_name": ""},
)


# ---------------------------------------------------------------------------
# 4. Generic kit: any other task (translation, Q&A, classification, code ...)
#    input: any JSON object; optional "max_words"
# ---------------------------------------------------------------------------
def _text_values(d: dict[str, Any]) -> list[tuple[str, str]]:
    out = []
    for k, v in d.items():
        if k == "max_words":
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        out.append((k, str(v)))
    return out


def generic_prompt_for(task_name: str, description: str | None) -> Callable[[dict[str, Any]], str]:
    def build(payload: dict[str, Any]) -> str:
        limit = f" Use at most {payload['max_words']} words." if payload.get("max_words") else ""
        return (f"Task: {task_name}. {description or ''}{limit}\n\n"
                f"Input (JSON):\n{json.dumps(payload, indent=2, ensure_ascii=False)}\n\n"
                "Reply with the output only.")
    return build


def score_relevance(text: str, d: dict[str, Any]) -> float:
    """How much of the input's vocabulary the output actually engages with."""
    terms = set(content_terms(" ".join(v for _, v in _text_values(d))))
    if not terms:
        return 10.0
    have = {w.lower() for w in _words(text)}
    return _clamp(10 * min(1.0, 2 * len(terms & have) / len(terms)))


def score_generic_length(text: str, d: dict[str, Any]) -> float:
    if d.get("max_words"):
        limit = int(d["max_words"])
        return length_fit(len(_words(text)), int(limit * 0.4), limit)
    return length_fit(len(_words(text)), 20, 200)


def simulate_generic(d: dict[str, Any], p: dict[str, Any], rng: random.Random) -> str:
    hit = _hit(p, rng)
    parts = [sentence(f"Regarding the {k.replace('_', ' ')}: {v}") for k, v in _text_values(d) if hit("relevance")]
    if not parts:
        parts.append("Here is a general response to the request.")
    if not hit("tone"):
        parts.append("This is GUARANTEED to work, act now!!!")
    if not hit("brevity"):
        parts.append(PADDING)
    if not hit("clarity") and len(parts) > 1:
        return ", and ".join(s.rstrip(".")[:1].lower() + s.rstrip(".")[1:] if i else s.rstrip(".")
                             for i, s in enumerate(parts)) + "."
    return " ".join(parts)


GENERIC_RULES = {
    "relevance": score_relevance,
    "clarity": readability,
    "readability": readability,
    "conciseness": score_generic_length,
    "professional tone": polite_tone,
}


def generic_kit(task_name: str = "Generic task", description: str | None = None) -> TaskKit:
    return TaskKit(
        key="generic",
        build_prompt=generic_prompt_for(task_name, description),
        system="You are a capable assistant. Follow the task exactly and reply with the output only.",
        rules=GENERIC_RULES,
        simulate=simulate_generic,
        input_template={"input": "", "max_words": 120},
    )


# ---------------------------------------------------------------------------
# 5. SQL query generation
#    input: {"question", "schema", "reference_sql", "required_keywords": [...], "required_tables": [...]}
#    The prompt never shows reference_sql; it only drives the demo agents.
# ---------------------------------------------------------------------------
SQL_PROSE = ("here is", "this query", "the following", "you can use")


def sql_prompt(payload: dict[str, Any]) -> str:
    return (
        "Write one PostgreSQL query that answers the question. Reply with the SQL only, "
        "ending with a semicolon.\n\n"
        f"Schema:\n{payload.get('schema', '')}\n\nQuestion: {payload.get('question', '')}"
    )


def _has_token(sql: str, token: str) -> bool:
    return re.search(r"\b" + r"\s+".join(map(re.escape, token.lower().split())) + r"\b", sql.lower()) is not None


def score_sql_correctness(text: str, d: dict[str, Any]) -> float:
    """Share of the clauses and tables the right answer needs that the query actually uses."""
    needed = list(d.get("required_keywords", [])) + list(d.get("required_tables", []))
    if not needed:
        return 10.0
    return _clamp(10 * sum(1 for t in needed if _has_token(text, t)) / len(needed))


def score_sql_syntax(text: str, d: dict[str, Any]) -> float:
    """Looks like one runnable statement: starts with SELECT/WITH, ends with ';', balanced brackets, no prose."""
    t = text.strip()
    s = 10.0
    if not re.match(r"(?is)^(select|with)\b", t):
        s -= 4
    if not t.endswith(";"):
        s -= 2
    if t.count("(") != t.count(")"):
        s -= 3
    if any(p in t.lower() for p in SQL_PROSE):
        s -= 3
    return _clamp(s)


def score_sql_readability(text: str, d: dict[str, Any]) -> float:
    """Upper-case keywords and one clause per line."""
    s = 10.0
    if re.search(r"\b(select|from|where|join|group by|order by)\b", text):  # lower-case keywords
        s -= 4
    if "\n" not in text.strip():
        s -= 4
    return _clamp(s)


def score_sql_length(text: str, d: dict[str, Any]) -> float:
    ref = len(_words(d.get("reference_sql", ""))) or 20
    return length_fit(len(_words(text)), int(ref * 0.6), int(ref * 1.5))


def simulate_sql(d: dict[str, Any], p: dict[str, Any], rng: random.Random) -> str:
    hit = _hit(p, rng)
    lines = [ln for ln in d.get("reference_sql", "SELECT 1;").strip().rstrip(";").splitlines() if ln.strip()]
    if not hit("accuracy") and len(lines) > 2:
        # forget one clause (a JOIN, WHERE, GROUP BY or HAVING line): the classic wrong answer
        droppable = [i for i, ln in enumerate(lines)
                     if re.match(r"(?i)\s*(join|left join|where|group by|having|order by)\b", ln)]
        if droppable:
            lines.pop(rng.choice(droppable))
    if not hit("brevity"):
        lines.append("-- extra sort added just in case\nORDER BY 1")
    sql = "\n".join(lines)
    if not hit("style"):
        sql = " ".join(ln.strip() for ln in sql.lower().splitlines() if not ln.strip().startswith("--"))
    sql += ";"
    if not hit("syntax"):
        sql = "Here is the query you can use: " + sql.rstrip(";")
    return sql


SQL_GENERATION = TaskKit(
    key="sql_generation",
    build_prompt=sql_prompt,
    system="You are an expert PostgreSQL developer. Reply with a single SQL query only.",
    rules={
        "correctness": score_sql_correctness,
        "valid syntax": score_sql_syntax,
        "readability": score_sql_readability,
        "conciseness": score_sql_length,
    },
    simulate=simulate_sql,
    input_template={"question": "", "schema": "", "reference_sql": "", "required_keywords": ["JOIN"],
                    "required_tables": [""]},
)


# ---------------------------------------------------------------------------
# 6. Review sentiment classification
#    input: {"product", "review", "expected_label": positive|negative|neutral, "aspects": [...]}
#    expected output:  "Label: negative\nReason: ..."
# ---------------------------------------------------------------------------
LABELS = ("positive", "negative", "neutral")


def sentiment_prompt(payload: dict[str, Any]) -> str:
    return (
        "Classify the sentiment of this customer review as positive, negative or neutral.\n"
        "Answer in exactly two lines:\nLabel: <positive|negative|neutral>\nReason: <one short sentence>\n\n"
        f"Product: {payload.get('product', '')}\nReview: {payload.get('review', '')}"
    )


def _label_of(text: str) -> str | None:
    m = re.search(r"(?im)^\s*label\s*:\s*(\w+)", text)
    if m and m.group(1).lower() in LABELS:
        return m.group(1).lower()
    found = [(text.lower().find(lbl), lbl) for lbl in LABELS if lbl in text.lower()]
    return min(found)[1] if found else None


def score_sentiment_accuracy(text: str, d: dict[str, Any]) -> float:
    return 10.0 if _label_of(text) == str(d.get("expected_label", "")).lower() else 0.0


def score_sentiment_reason(text: str, d: dict[str, Any]) -> float:
    return points_covered(text, d.get("aspects", []), threshold=1.0)


def score_sentiment_format(text: str, d: dict[str, Any]) -> float:
    s = 10.0
    if not re.search(r"(?im)^\s*label\s*:\s*(positive|negative|neutral)\s*$", text):
        s -= 6
    if not re.search(r"(?im)^\s*reason\s*:", text):
        s -= 4
    return _clamp(s)


def score_sentiment_length(text: str, d: dict[str, Any]) -> float:
    return length_fit(len(_words(text)), 6, 40)


def simulate_sentiment(d: dict[str, Any], p: dict[str, Any], rng: random.Random) -> str:
    hit = _hit(p, rng)
    expected = str(d.get("expected_label", "neutral")).lower()
    label = expected if hit("accuracy") else rng.choice([lbl for lbl in LABELS if lbl != expected])
    aspects = d.get("aspects", [])
    if hit("explanation") and aspects:
        reason = f"The customer talks about the {' and the '.join(aspects)}."
    else:
        reason = "The overall feeling of the text."
    if not hit("brevity"):
        reason += " " + PADDING
    if hit("format"):
        return f"Label: {label}\nReason: {reason}"
    return f"I would say this review is mostly {label}. {reason}"


SENTIMENT = TaskKit(
    key="sentiment",
    build_prompt=sentiment_prompt,
    system="You are a precise review analyst. Follow the answer format exactly.",
    rules={
        "accuracy": score_sentiment_accuracy,
        "explanation": score_sentiment_reason,
        "format": score_sentiment_format,
        "conciseness": score_sentiment_length,
    },
    simulate=simulate_sentiment,
    input_template={"product": "", "review": "", "expected_label": "positive", "aspects": [""]},
)


# ---------------------------------------------------------------------------
# 7. Product description writing
#    input: {"product_name", "features": [...], "audience", "max_words"}
# ---------------------------------------------------------------------------
HARD_SELL = ("best in the world", "buy now", "act now", "once in a lifetime", "unbeatable")


def product_prompt(payload: dict[str, Any]) -> str:
    feats = "; ".join(payload.get("features", []))
    return (
        f"Write an online-store product description of at most {payload.get('max_words', 80)} words "
        f"for {payload.get('product_name')}, aimed at {payload.get('audience')}.\n"
        f"Mention these features: {feats}.\nPlain text, friendly and honest, no hype."
    )


def score_feature_coverage(text: str, d: dict[str, Any]) -> float:
    return points_covered(text, d.get("features", []))


def score_audience_fit(text: str, d: dict[str, Any]) -> float:
    low = text.lower()
    s = 0.0
    if coverage(text, d.get("audience", "")) >= 0.5:
        s += 6
    if any(w in low for w in ("you ", "your ")):
        s += 4
    return _clamp(s)


def score_product_tone(text: str, d: dict[str, Any]) -> float:
    return polite_tone(text, d, HARD_SELL)


def score_product_length(text: str, d: dict[str, Any]) -> float:
    limit = int(d.get("max_words", 80))
    return length_fit(len(_words(text)), int(limit * 0.4), limit)


def simulate_product(d: dict[str, Any], p: dict[str, Any], rng: random.Random) -> str:
    hit = _hit(p, rng)
    name = d.get("product_name", "this product")
    parts = [f"Meet the {name}, made for {d.get('audience')}." if hit("audience")
             else f"Introducing the {name}."]
    feats = [f for f in d.get("features", []) if hit("coverage")]
    if feats:
        parts.append("It offers " + "; ".join(feats) + ".")
    if hit("audience"):
        parts.append("Everything you need, without the fuss.")
    if not hit("tone"):
        parts.append(rng.choice(["The best in the world, buy now!!!", "UNBEATABLE value, act now!"]))
    if not hit("brevity"):
        parts.append(PADDING)
    return " ".join(parts)


PRODUCT_DESCRIPTION = TaskKit(
    key="product_description",
    build_prompt=product_prompt,
    system="You are an honest e-commerce copywriter. Reply with the description only.",
    rules={
        "feature coverage": score_feature_coverage,
        "audience fit": score_audience_fit,
        "professional tone": score_product_tone,
        "conciseness": score_product_length,
    },
    simulate=simulate_product,
    input_template={"product_name": "", "features": ["", ""], "audience": "", "max_words": 80},
)


# ---------------------------------------------------------------------------
KITS: dict[str, TaskKit] = {
    "cold email generation": COLD_EMAIL,
    "text summarization": SUMMARIZATION,
    "support reply": SUPPORT_REPLY,
    "sql query generation": SQL_GENERATION,
    "review sentiment classification": SENTIMENT,
    "product description": PRODUCT_DESCRIPTION,
}


def kit_for(task_name: str | None, description: str | None = None) -> TaskKit:
    """The kit for a task name; unknown tasks get the generic kit."""
    return KITS.get((task_name or "").strip().lower()) or generic_kit(task_name or "Generic task", description)
