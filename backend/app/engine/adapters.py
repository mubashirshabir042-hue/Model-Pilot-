"""Agent adapters: one uniform interface for every kind of agent under test.

    adapter.generate(test_case_input, case_meta) -> AgentOutput

* SimulatedAdapter  - deterministic demo agent driven by a "profile" stored in
                      agent_versions.config (no network, no cost, repeatable).
* RecordedAdapter   - replays outputs saved in config["recorded_outputs"].
* HttpAdapter       - POSTs the input to an agent the team hosts.
* LLMAdapter        - calls a real Claude model through the Anthropic SDK.
"""
from __future__ import annotations

import hashlib
import random
import time
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import settings


@dataclass
class AgentOutput:
    status: str  # success | failed | timeout | error
    text: str | None
    latency_ms: int
    input_tokens: int
    output_tokens: int
    error: str | None = None


def build_prompt(payload: dict[str, Any]) -> str:
    """The identical instruction every agent receives (fairness requirement)."""
    return (
        "Write a B2B cold email (plain text, 60-150 words, no subject line).\n"
        f"Prospect: {payload.get('prospect_name')} ({payload.get('title')}) at "
        f"{payload.get('company')}, a {payload.get('company_size')}-person "
        f"{payload.get('industry')} company.\n"
        f"Their pain point: {payload.get('pain_point')}.\n"
        f"Our product: {payload.get('product')}.\n"
        f"Sender: {payload.get('sender_name')}. Goal: {payload.get('goal')}.\n"
        "End with one clear call to action."
    )


def estimate_tokens(text: str) -> int:
    return max(1, round(len(text) / 4))


class BaseAdapter:
    def __init__(self, version: dict[str, Any], timeout_seconds: int):
        self.version = version
        self.config = version.get("config") or {}
        self.timeout_seconds = timeout_seconds

    def generate(self, payload: dict[str, Any], meta: dict[str, Any]) -> AgentOutput:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Simulated agent
# ---------------------------------------------------------------------------
SPAM_PHRASES = ["ACT NOW", "guaranteed results", "limited time offer", "100% free"]


class SimulatedAdapter(BaseAdapter):
    """Builds a realistic email whose quality follows the agent's profile.

    Each trait in the profile (0..1) is the probability that the agent does
    the "right thing" for that criterion, so better profiles produce better
    emails on average, yet individual outputs still vary between runs.
    """

    def _rng(self, meta: dict[str, Any]) -> random.Random:
        key = f"{self.version['version_id']}|{meta['test_case_id']}|{meta['attempt']}|{meta['run_seed']}"
        return random.Random(int(hashlib.sha256(key.encode()).hexdigest()[:12], 16))

    def generate(self, payload, meta):
        p = self.config.get("profile", {})
        rng = self._rng(meta)
        prompt = build_prompt(payload)
        in_tokens = estimate_tokens(prompt) + 40

        lo, hi = p.get("latency_ms", [1000, 2000])
        latency = rng.randint(lo, hi)
        if meta.get("difficulty") == "hard":
            latency = int(latency * 1.25)

        # --- failures --------------------------------------------------------
        if rng.random() < p.get("failure_rate", 0.05):
            kind = rng.choice(["timeout", "error", "failed"])
            if kind == "timeout":
                return AgentOutput("timeout", None, self.timeout_seconds * 1000, in_tokens, 0,
                                   f"No response within {self.timeout_seconds}s")
            if kind == "error":
                return AgentOutput("error", None, rng.randint(150, 400), in_tokens, 0,
                                   "Upstream rate limit (HTTP 429)")
            return AgentOutput("failed", "", latency, in_tokens, 2,
                               "Empty or unusable output")

        text = self._compose(payload, p, rng)
        return AgentOutput("success", text, latency, in_tokens, estimate_tokens(text))

    def _compose(self, d, p, rng) -> str:
        style = p.get("style", "template")
        hit = lambda trait: rng.random() < p.get(trait, 0.5)  # noqa: E731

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


# ---------------------------------------------------------------------------
# Recorded outputs (manually entered results)
# ---------------------------------------------------------------------------
class RecordedAdapter(BaseAdapter):
    def generate(self, payload, meta):
        rec = (self.config.get("recorded_outputs") or {}).get(str(meta["case_number"]))
        if not rec:
            return AgentOutput("failed", None, 0, 0, 0, "No recorded output for this test case")
        text = rec.get("text", "")
        return AgentOutput(rec.get("status", "success"), text, int(rec.get("latency_ms", 0)),
                           estimate_tokens(build_prompt(payload)), estimate_tokens(text),
                           rec.get("error"))


# ---------------------------------------------------------------------------
# HTTP agent hosted by the team: POST {"prompt", "input"} -> {"output": "..."}
# ---------------------------------------------------------------------------
class HttpAdapter(BaseAdapter):
    def generate(self, payload, meta):
        prompt = build_prompt(payload)
        start = time.perf_counter()
        try:
            r = httpx.post(self.version["endpoint_url"], json={"prompt": prompt, "input": payload},
                           timeout=self.timeout_seconds)
            latency = int((time.perf_counter() - start) * 1000)
            r.raise_for_status()
            text = r.json().get("output", "")
            status = "success" if text.strip() else "failed"
            return AgentOutput(status, text, latency, estimate_tokens(prompt), estimate_tokens(text),
                               None if status == "success" else "Empty output")
        except httpx.TimeoutException:
            return AgentOutput("timeout", None, self.timeout_seconds * 1000, estimate_tokens(prompt), 0,
                               f"No response within {self.timeout_seconds}s")
        except Exception as exc:  # network / HTTP / JSON errors are agent errors
            return AgentOutput("error", None, int((time.perf_counter() - start) * 1000),
                               estimate_tokens(prompt), 0, str(exc)[:300])


# ---------------------------------------------------------------------------
# Live Claude model via the official Anthropic SDK (optional)
# ---------------------------------------------------------------------------
class LLMAdapter(BaseAdapter):
    def generate(self, payload, meta):
        import anthropic  # imported lazily so the demo runs without the package configured

        prompt = build_prompt(payload)
        client = anthropic.Anthropic(timeout=self.timeout_seconds, max_retries=1)
        start = time.perf_counter()
        try:
            response = client.beta.messages.create(
                model=self.version["model_name"],
                max_tokens=int(self.config.get("max_tokens", 2000)),
                output_config={"effort": self.config.get("effort", "low")},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system="You are a B2B sales development representative. Reply with the email body only.",
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.APITimeoutError:
            return AgentOutput("timeout", None, self.timeout_seconds * 1000, estimate_tokens(prompt), 0,
                               f"No response within {self.timeout_seconds}s")
        except anthropic.RateLimitError:
            return AgentOutput("error", None, int((time.perf_counter() - start) * 1000),
                               estimate_tokens(prompt), 0, "Rate limited (HTTP 429)")
        except anthropic.APIStatusError as exc:
            return AgentOutput("error", None, int((time.perf_counter() - start) * 1000),
                               estimate_tokens(prompt), 0, f"API error {exc.status_code}")
        except anthropic.APIConnectionError:
            return AgentOutput("error", None, int((time.perf_counter() - start) * 1000),
                               estimate_tokens(prompt), 0, "Could not reach the Anthropic API")

        latency = int((time.perf_counter() - start) * 1000)
        usage = response.usage
        if response.stop_reason == "refusal":
            return AgentOutput("failed", None, latency, usage.input_tokens, usage.output_tokens,
                               "Model declined the request")
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        status = "success" if text else "failed"
        return AgentOutput(status, text, latency, usage.input_tokens, usage.output_tokens,
                           None if text else "Empty output")


ADAPTERS = {
    "simulated": SimulatedAdapter,
    "recorded": RecordedAdapter,
    "http": HttpAdapter,
    "llm": LLMAdapter,
}


def get_adapter(version: dict[str, Any], timeout_seconds: int) -> BaseAdapter:
    return ADAPTERS[version["adapter_type"]](version, timeout_seconds)


def llm_available() -> bool:
    return bool(settings.anthropic_api_key)
