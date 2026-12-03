"""Provider-agnostic model layer (LiteLLM). Per-stage routing with fallback chains.

Model strings are LiteLLM ids: "anthropic/claude-sonnet-5-5", "gemini/gemini-2.5-pro",
"openai/gpt-5", "ollama/llama3.1". Override per stage via HW_MODEL_<STAGE> (comma list = fallback chain).
"""
import os
import time

import litellm

STAGES = ("intent", "architecture", "sourcing", "schematic", "pcb", "enclosure", "critique")
DEFAULT_MODEL = "anthropic/claude-sonnet-5-5"


def models_for(stage: str) -> list[str]:
    raw = os.environ.get(f"HW_MODEL_{stage.upper()}") or os.environ.get("HW_MODEL") or DEFAULT_MODEL
    return [m.strip() for m in raw.split(",") if m.strip()]


def is_local(model: str) -> bool:
    return model.split("/", 1)[0] in {"ollama", "ollama_chat", "lm_studio", "llamafile"}


def complete(stage: str, messages: list[dict], **kw):
    """Try each model of the stage's chain in order; raise the last error if all fail."""
    last: Exception | None = None
    delay = float(os.environ.get("HW_CALL_DELAY", "0") or 0)  # seconds between calls: keeps free tiers under their RPM cap
    for m in models_for(stage):
        try:
            if delay:
                time.sleep(delay)
            return litellm.completion(model=m, messages=messages, num_retries=kw.pop("num_retries", 2), **kw)  # backoff on 429s
        except Exception as e:  # fall through to next provider
            last = e
    raise RuntimeError(f"all models failed for stage {stage}: {models_for(stage)}") from last
