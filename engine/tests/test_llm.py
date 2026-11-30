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
