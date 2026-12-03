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


def _reason(e: Exception) -> str:
    """Why a call failed, in one line, redacted: status code + message, with a hint for the common cases."""
    from .crash import redact
    code = getattr(e, "status_code", None)
    msg = redact(str(e)).replace("litellm.", "").replace("\n", " ")
    hint = {410: " (the provider has retired this model: pick another in HW_MODEL)", 404: " (model name not found for your account: check HW_MODEL)",
            401: " (the API key was rejected: re-run `sfp setup --keys`)", 429: " (rate limit: raise HW_CALL_DELAY or wait a minute)"}.get(code, "")
    return f"HTTP {code}{hint}: {msg[:160]}" if code else f"{type(e).__name__}: {msg[:160]}"


def _provider_kwargs(model: str, kw: dict) -> dict:
    """Reasoning models on NVIDIA's endpoint think by default: slower and 8x more tokens for no gain on short JSON answers."""
    if model.startswith("nvidia_nim/") and not os.environ.get("HW_THINKING") and "extra_body" not in kw:
        return {**kw, "extra_body": {"chat_template_kwargs": {"enable_thinking": False}}}
    return kw


def complete(stage: str, messages: list[dict], **kw):
    """Try each model of the stage's chain in order; raise the last error if all fail."""
    last: Exception | None = None
    errors: list[str] = []
    delay = float(os.environ.get("HW_CALL_DELAY", "0") or 0)  # seconds between calls: keeps free tiers under their RPM cap
    for m in models_for(stage):
        try:
            if delay:
                time.sleep(delay)
            return litellm.completion(model=m, messages=messages, num_retries=kw.get("num_retries", 2), **{k: v for k, v in _provider_kwargs(m, kw).items() if k != "num_retries"})  # backoff on 429s
        except Exception as e:  # fall through to next provider
            last = e
            errors.append(f"{m}: {_reason(e)}")
    raise RuntimeError(f"all models failed for stage {stage}: " + " | ".join(errors)) from last
