"""Stage 1: prompt -> structured Spec (the LLM only names what is needed; tools find the parts)."""
import json
import re

from pydantic import BaseModel, Field

from . import llm

SYSTEM = """You are a hardware architect. Turn the user's product idea into JSON only, no prose:
{"summary": str, "budget_usd": number|null, "constraints": [str],
 "blocks": [{"role": str, "query": str, "qty": int, "notes": str}]}
Each block is one part the board needs (MCU module, regulator, sensor, connector, passives that matter...).
"query" is a short supplier search string, e.g. "ESP32-C3-MINI-1" or "TP4056". Prefer pre-certified modules and
common parts. If the user named parts, use exactly those."""


class Block(BaseModel):
    role: str
    query: str
    qty: int = 1
    notes: str = ""


class Spec(BaseModel):
    prompt: str = ""
    summary: str
    budget_usd: float | None = None
    quantity: int = 1  # boards to build
    constraints: list[str] = Field(default_factory=list)
    blocks: list[Block]


def parse_intent(prompt: str, budget: float | None = None, quantity: int = 1) -> Spec:
    text = llm.complete("intent", [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
                        ).choices[0].message.content
    m = re.search(r"\{.*\}", text, re.S)  # models sometimes wrap JSON in fences
    if not m:
        raise ValueError(f"no JSON in model reply: {text[:200]}")
    spec = Spec(**json.loads(m.group()), prompt=prompt, quantity=quantity)
    spec.budget_usd = budget if budget is not None else spec.budget_usd
    return spec
