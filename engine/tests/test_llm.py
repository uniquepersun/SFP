from hwagent import llm


def test_stage_override_and_chain(monkeypatch):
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
