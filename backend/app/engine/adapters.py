"""Agent adapters: one uniform interface for every kind of agent under test.

    adapter.generate(test_case_input, case_meta) -> AgentOutput

Every adapter gets the benchmark's TaskKit (task_kits.py), which supplies the prompt,
so agents of any task category are tested the same way.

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


ADAPTERS = {
    "simulated": SimulatedAdapter,
    "recorded": RecordedAdapter,
    "http": HttpAdapter,
    "llm": LLMAdapter,
}


def get_adapter(version: dict[str, Any], timeout_seconds: int, kit: TaskKit = COLD_EMAIL) -> BaseAdapter:
    return ADAPTERS[version["adapter_type"]](version, timeout_seconds, kit)


def llm_available() -> bool:
    return bool(settings.anthropic_api_key)
