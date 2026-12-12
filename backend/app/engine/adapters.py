"""Agent adapters: one uniform interface for every kind of agent under test.

    adapter.generate(test_case_input, case_meta) -> AgentOutput

Every adapter gets the benchmark's TaskKit (task_kits.py), which supplies the prompt,
so agents of any task category are tested the same way.

* SimulatedAdapter  - deterministic demo agent driven by a "profile" stored in
                      agent_versions.config (no network, no cost, repeatable).
* RecordedAdapter   - replays outputs saved in config["recorded_outputs"].
* HttpAdapter       - POSTs the input to an agent the team hosts.
* LLMAdapter        - calls a real Claude model through the Anthropic SDK.
* GroqAdapter       - calls a real open model hosted on Groq (chat completions API)
                      (adapter_type 'llm' with config {"provider": "groq"}).
"""
from __future__ import annotations

import hashlib
import random
import time
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import settings
from .task_kits import COLD_EMAIL, TaskKit, email_prompt


@dataclass
class AgentOutput:
    status: str  # success | failed | timeout | error
    text: str | None
    latency_ms: int
    input_tokens: int
    output_tokens: int
    error: str | None = None


# Backward-compatible name: the cold-email prompt. Other tasks use kit.build_prompt.
build_prompt = email_prompt


def estimate_tokens(text: str) -> int:
    return max(1, round(len(text) / 4))


class BaseAdapter:
    def __init__(self, version: dict[str, Any], timeout_seconds: int, kit: TaskKit = COLD_EMAIL):
        self.version = version
        self.config = version.get("config") or {}
        self.timeout_seconds = timeout_seconds
        self.kit = kit

    def prompt(self, payload: dict[str, Any]) -> str:
        return self.kit.build_prompt(payload)

    def generate(self, payload: dict[str, Any], meta: dict[str, Any]) -> AgentOutput:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Simulated agent
# ---------------------------------------------------------------------------
class SimulatedAdapter(BaseAdapter):
    """Deterministic demo agent. The task kit writes the output; the profile in
    agent_versions.config sets how often the agent does the "right thing" for
    each criterion (traits 0..1), plus its latency range and failure rate.
    """

    def _rng(self, meta: dict[str, Any]) -> random.Random:
        key = f"{self.version['version_id']}|{meta['test_case_id']}|{meta['attempt']}|{meta['run_seed']}"
        return random.Random(int(hashlib.sha256(key.encode()).hexdigest()[:12], 16))

    def generate(self, payload, meta):
        p = self.config.get("profile", {})
        rng = self._rng(meta)
        prompt = self.prompt(payload)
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

        text = self.kit.simulate(payload, p, rng)
        return AgentOutput("success", text, latency, in_tokens, estimate_tokens(text))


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
                           estimate_tokens(self.prompt(payload)), estimate_tokens(text),
                           rec.get("error"))


# ---------------------------------------------------------------------------
# HTTP agent hosted by the team: POST {"prompt", "input"} -> {"output": "..."}
# ---------------------------------------------------------------------------
class HttpAdapter(BaseAdapter):
    def generate(self, payload, meta):
        prompt = self.prompt(payload)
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

        prompt = self.prompt(payload)
        client = anthropic.Anthropic(timeout=self.timeout_seconds, max_retries=1)
        start = time.perf_counter()
        try:
            response = client.beta.messages.create(
                model=self.version["model_name"],
                max_tokens=int(self.config.get("max_tokens", 2000)),
                output_config={"effort": self.config.get("effort", "low")},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=self.kit.system,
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


# ---------------------------------------------------------------------------
# Live model hosted on Groq (OpenAI-compatible chat completions, optional)
#   POST https://api.groq.com/openai/v1/chat/completions   Authorization: Bearer $GROQ_API_KEY
# ---------------------------------------------------------------------------
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _retry_after(r: "httpx.Response") -> float:
    """Seconds to wait, from the Retry-After header or the 'try again in 3.2s' message."""
    import re
    try:
        return float(r.headers.get("retry-after"))
    except (TypeError, ValueError):
        m = re.search(r"try again in ([0-9.]+)s", r.text)
        return float(m.group(1)) if m else 5.0


class GroqAdapter(BaseAdapter):
    def generate(self, payload, meta):
        prompt = self.prompt(payload)
        est_in = estimate_tokens(prompt)
        if not settings.groq_api_key:
            return AgentOutput("error", None, 0, est_in, 0, "GROQ_API_KEY is not set in .env")

        body = {
            "model": self.version["model_name"],
            "messages": [{"role": "system", "content": self.kit.system},
                         {"role": "user", "content": prompt}],
            "max_completion_tokens": int(self.config.get("max_completion_tokens", 2000)),
        }
        # The free tier allows ~8,000 tokens per minute: on HTTP 429 wait as Groq asks and retry.
        retries = int(self.config.get("rate_limit_retries", 3))
        for attempt in range(retries + 1):
            start = time.perf_counter()  # latency covers only the final attempt
            try:
                r = httpx.post(GROQ_URL, json=body, timeout=self.timeout_seconds,
                               headers={"Authorization": f"Bearer {settings.groq_api_key}"})
            except httpx.TimeoutException:
                return AgentOutput("timeout", None, self.timeout_seconds * 1000, est_in, 0,
                                   f"No response within {self.timeout_seconds}s")
            except httpx.HTTPError:
                return AgentOutput("error", None, int((time.perf_counter() - start) * 1000), est_in, 0,
                                   "Could not reach the Groq API")
            if r.status_code != 429 or attempt == retries:
                break
            time.sleep(min(30.0, _retry_after(r)) + 0.5)
        latency = int((time.perf_counter() - start) * 1000)

        if r.status_code != 200:
            try:
                detail = (r.json().get("error") or {}).get("message", "")
            except (ValueError, AttributeError):
                detail = ""
            import re
            detail = re.sub(r"\s*in organization `[^`]*`", "", detail)  # keep account ids out of the DB
            label = {401: "invalid API key", 403: "access denied", 429: "rate limited"}.get(r.status_code, "")
            return AgentOutput("error", None, latency, est_in, 0,
                               f"Groq API error {r.status_code} {label} {detail}".strip()[:300])

        data = r.json()
        usage = data.get("usage") or {}
        choice = (data.get("choices") or [{}])[0]
        text = ((choice.get("message") or {}).get("content") or "").strip()
        status = "success" if text else "failed"
        error = None if text else (
            "Output cut off (max_completion_tokens reached)" if choice.get("finish_reason") == "length"
            else "Empty output")
        return AgentOutput(status, text, latency, int(usage.get("prompt_tokens", est_in)),
                           int(usage.get("completion_tokens", estimate_tokens(text))), error)


ADAPTERS = {
    "simulated": SimulatedAdapter,
    "recorded": RecordedAdapter,
    "http": HttpAdapter,
    "llm": LLMAdapter,
}


def llm_provider(version: dict[str, Any]) -> str:
    """'anthropic' for Claude models, 'groq' for everything else (or when config.provider says so)."""
    provider = (version.get("config") or {}).get("provider")
    if provider in ("anthropic", "groq"):
        return provider
    return "anthropic" if (version.get("model_name") or "").lower().startswith("claude") else "groq"


def get_adapter(version: dict[str, Any], timeout_seconds: int, kit: TaskKit = COLD_EMAIL) -> BaseAdapter:
    if version["adapter_type"] == "llm" and llm_provider(version) == "groq":
        return GroqAdapter(version, timeout_seconds, kit)
    return ADAPTERS[version["adapter_type"]](version, timeout_seconds, kit)


def llm_available() -> bool:
    return bool(settings.anthropic_api_key)


def groq_available() -> bool:
    return bool(settings.groq_api_key)
