import httpx
import pytest

from app.engine import adapters
from app.engine.adapters import OpenAICompatibleAdapter, valid_key_name
from app.engine.task_kits import kit_for

VERSION = {"adapter_type": "openai_compatible", "endpoint_url": "https://api.example.test/v1",
           "model_name": "demo-model", "config": {"api_key_env": "DEMO_API_KEY"}}
PAYLOAD = {"customer_name": "Hamza", "issue": "card blocked"}


def fake_post(status=200, content="Hi Hamza, sorry about that.", seen=None):
    def post(url, json, headers, timeout):
        if seen is not None:
            seen.update(url=url, json=json, headers=headers)
        body = {"choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 30}}
        return httpx.Response(status, json=body if status == 200 else {"error": "x"})
    return post


def test_sends_openai_request_and_reads_answer(monkeypatch):
    seen = {}
    monkeypatch.setenv("DEMO_API_KEY", "secret")
    monkeypatch.setattr(adapters.httpx, "post", fake_post(seen=seen))
    out = OpenAICompatibleAdapter(VERSION, 10, kit_for("Support Reply")).generate(PAYLOAD, {"case_number": 1})
    assert out.status == "success" and out.text.startswith("Hi Hamza")
    assert (out.input_tokens, out.output_tokens) == (120, 30)
    assert seen["url"] == "https://api.example.test/v1/chat/completions"
    assert seen["json"]["model"] == "demo-model"
    assert seen["headers"]["Authorization"] == "Bearer secret"


def test_reports_missing_key_and_http_errors(monkeypatch):
    monkeypatch.delenv("DEMO_API_KEY", raising=False)
    out = OpenAICompatibleAdapter(VERSION, 10, kit_for("Support Reply")).generate(PAYLOAD, {"case_number": 1})
    assert out.status == "error" and "not set" in out.error
    monkeypatch.setenv("DEMO_API_KEY", "secret")
    monkeypatch.setattr(adapters.time, "sleep", lambda s: None)
    monkeypatch.setattr(adapters.httpx, "post", fake_post(status=429))
    out = OpenAICompatibleAdapter(VERSION, 10, kit_for("Support Reply")).generate(PAYLOAD, {"case_number": 1})
    assert out.status == "error" and "rate limited" in out.error


def test_strips_reasoning_and_blocks_unsafe_key_names(monkeypatch):
    monkeypatch.setenv("DEMO_API_KEY", "secret")
    for wrapped in ("<think>hmm</think>Hello there.", "<thought>The user wants</thought>\nHello there."):
        monkeypatch.setattr(adapters.httpx, "post", fake_post(content=wrapped))
        out = OpenAICompatibleAdapter(VERSION, 10, kit_for("Support Reply")).generate(PAYLOAD, {"case_number": 1})
        assert out.text == "Hello there."
    assert valid_key_name("GROQ_API_KEY") and valid_key_name("HF_TOKEN") and valid_key_name("")
    for bad in ("DATABASE_URL", "PATH", "groq_api_key"):
        assert not valid_key_name(bad)
        with pytest.raises(ValueError):
            from app.schemas import VersionIn
            VersionIn(version_label="v1", adapter_type="openai_compatible", endpoint_url="https://x.test/v1",
                      model_name="m", config={"api_key_env": bad})


def test_key_typed_in_form_is_stored_in_config_and_used(monkeypatch):
    from app.schemas import VersionIn
    v = VersionIn(version_label="v1", adapter_type="openai_compatible", endpoint_url="https://x.test/v1",
                  model_name="m", api_key="gsk_formkey123")
    assert v.config["api_key"] == "gsk_formkey123" and v.api_key is None
    seen = {}
    monkeypatch.delenv("DEMO_API_KEY", raising=False)
    monkeypatch.setattr(adapters.httpx, "post", fake_post(seen=seen))
    version = {**VERSION, "config": v.config}
    out = OpenAICompatibleAdapter(version, 10, kit_for("Support Reply")).generate(PAYLOAD, {"case_number": 1})
    assert out.status == "success" and seen["headers"]["Authorization"] == "Bearer gsk_formkey123"


def test_retries_once_after_a_dropped_connection(monkeypatch):
    calls = []
    ok = fake_post()
    def flaky(url, json, headers, timeout):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("SSL: UNEXPECTED_EOF_WHILE_READING")
        return ok(url, json, headers, timeout)
    monkeypatch.setenv("DEMO_API_KEY", "secret")
    monkeypatch.setattr(adapters.httpx, "post", flaky)
    monkeypatch.setattr(adapters.time, "sleep", lambda s: None)
    out = OpenAICompatibleAdapter({**VERSION, "model_name": " demo-model "}, 10,
                                  kit_for("Support Reply")).generate(PAYLOAD, {"case_number": 1})
    assert out.status == "success" and len(calls) == 2


def test_waits_and_retries_when_rate_limited(monkeypatch):
    calls = []
    ok = fake_post()
    busy = fake_post(status=429)
    def sometimes_busy(url, json, headers, timeout):
        calls.append(1)
        return busy(url, json, headers, timeout) if len(calls) == 1 else ok(url, json, headers, timeout)
    monkeypatch.setenv("DEMO_API_KEY", "secret")
    monkeypatch.setattr(adapters.httpx, "post", sometimes_busy)
    monkeypatch.setattr(adapters.time, "sleep", lambda s: None)
    out = OpenAICompatibleAdapter(VERSION, 10, kit_for("Support Reply")).generate(PAYLOAD, {"case_number": 1})
    assert out.status == "success" and len(calls) == 2
