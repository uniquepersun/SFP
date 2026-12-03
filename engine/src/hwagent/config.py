"""Load API keys from a git-ignored .env file. Never prints, logs or returns key values."""
import os
from pathlib import Path


def candidates() -> list[Path]:
    here = Path.cwd()
    return [here / ".env", here.parent / ".env", Path.home() / ".config" / "hwagent" / ".env"]


def load_env(paths: list[Path] | None = None) -> list[Path]:
    """Read KEY=VALUE lines into os.environ without overriding variables already set. Returns the files used."""
    used = []
    for p in paths if paths is not None else candidates():
        if not p.is_file():
            continue
        for line in p.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip().removeprefix("export ").strip(), v.strip().strip("'\"")
            if k and v and k not in os.environ:
                os.environ[k] = v
        used.append(p)
    _apply_aliases()
    return used


ALIASES = {"NVIDIA_API_KEY": "NVIDIA_NIM_API_KEY"}  # NVIDIA's own sample uses the first name, LiteLLM reads the second


def _apply_aliases() -> None:
    for a, target in ALIASES.items():
        if os.environ.get(a) and not os.environ.get(target):
            os.environ[target] = os.environ[a]


PROVIDER_KEYS = {  # model prefix -> env var names that unlock it (checked against LiteLLM)
    "groq": ["GROQ_API_KEY"], "gemini": ["GEMINI_API_KEY", "GOOGLE_API_KEY"], "openrouter": ["OPENROUTER_API_KEY"],
    "nvidia_nim": ["NVIDIA_NIM_API_KEY"], "anthropic": ["ANTHROPIC_API_KEY"], "openai": ["OPENAI_API_KEY"],
}


def keys_present() -> dict[str, bool]:
    return {prov: any(os.environ.get(v) for v in vs) for prov, vs in PROVIDER_KEYS.items()}
