import pytest
from hwagent import llm


def test_stage_override_and_chain(monkeypatch):
    monkeypatch.delenv("HW_MODEL", raising=False)  # a developer .env loaded by an earlier test must not leak in
    monkeypatch.delenv("HW_MODEL_PCB", raising=False)
    monkeypatch.setenv("HW_MODEL_SCHEMATIC", "openai/gpt-5, ollama/llama3.1")
    assert llm.models_for("schematic") == ["openai/gpt-5", "ollama/llama3.1"]
    assert llm.models_for("pcb") == [llm.DEFAULT_MODEL]
    assert llm.is_local("ollama/llama3.1") and not llm.is_local("openai/gpt-5")


def test_fallback(monkeypatch):
    monkeypatch.setenv("HW_MODEL_INTENT", "a/x,b/y")

    def fake(model, messages, **kw):
        if model == "a/x":
            raise RuntimeError("down")
        return model

    monkeypatch.setattr(llm.litellm, "completion", fake)
    assert llm.complete("intent", []) == "b/y"


def test_rate_limit_retries_and_delay_are_applied(monkeypatch):
    seen = {}
    monkeypatch.setenv("HW_CALL_DELAY", "0.01")
    monkeypatch.setenv("HW_MODEL_INTENT", "groq/x")
    monkeypatch.setattr(llm.litellm, "completion", lambda **kw: seen.update(kw) or "ok")
    assert llm.complete("intent", []) == "ok" and seen["num_retries"] == 2


def test_nvidia_models_get_thinking_off_unless_asked(monkeypatch):
    seen = {}
    monkeypatch.setattr(llm.litellm, "completion", lambda **kw: seen.update(kw) or "ok")
    monkeypatch.setenv("HW_MODEL_INTENT", "nvidia_nim/nvidia/nemotron-x")
    monkeypatch.delenv("HW_THINKING", raising=False)
    llm.complete("intent", [])
    assert seen["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    seen.clear()
    monkeypatch.setenv("HW_THINKING", "1")
    llm.complete("intent", [])
    assert "extra_body" not in seen
    seen.clear()
    monkeypatch.setenv("HW_MODEL_INTENT", "groq/x")
    monkeypatch.delenv("HW_THINKING")
    llm.complete("intent", [])
    assert "extra_body" not in seen  # only NVIDIA models get it


def test_failure_message_says_why_and_never_leaks_the_key(monkeypatch):
    class Gone(Exception):
        status_code = 410
    def boom(**kw):
        raise Gone("Error code: 410 with key gsk_leakleakleakleakleak1234")
    monkeypatch.setattr(llm.litellm, "completion", boom)
    monkeypatch.setenv("HW_MODEL_INTENT", "nvidia_nim/meta/old-model")
    with pytest.raises(RuntimeError) as e:
        llm.complete("intent", [])
    m = str(e.value)
    assert "nvidia_nim/meta/old-model: HTTP 410" in m and "retired" in m and "gsk_leakleak" not in m
