"""Talk first, build second: SFP asks what it needs to know (at most two rounds), then designs. Used by the terminal and the web app."""
import json
import re

from . import llm, tools
from .blocks import catalog_text
from .guardrails import screen_prompt

MAX_ROUNDS = 2
SYSTEM = """You are SFP, a hardware design agent that turns an idea into a board, an enclosure and product renders.
Decide whether the user's request is specific enough to design. Reply with JSON only:
{"ready": true|false, "message": "one friendly sentence", "questions": [{"q": "short question", "options": ["2 to 4 short suggested answers"]}]}
Use ready=false (and 1 to 3 questions) when the message is a greeting, vague, or lacks essentials: what the device should do and what it senses or shows. Let the architect choose styling and controller unless the user has a preference. Never ask what is already answered.
Use ready=true when you can design it; then "message" is one sentence summarising the plan and "questions" is []. Supported platforms are the USB-C ESP32-C3 and micro-USB Raspberry Pi Pico carrier. Offer Pico when a controller preference would materially change the design. Ask whether an external module is acceptable if the requested sensor or display requires one. Case finishes: glass, frosted, aluminium or plastic in many colours.""" + "\nAvailable hardware:\n" + catalog_text()


def brief_from(history: list[dict]) -> str:
    """The user's side of the conversation, with the answers kept next to the questions they answer."""
    out, q = [], ""
    for m in history:
        if m["role"] == "assistant":
            q = m.get("questions_text", "")
        else:
            out.append(m["content"] if not q else f"{m['content']}  (answering: {q})")
            q = ""
    return "\n".join(out)


def clarify(history: list[dict], complete=llm.complete) -> dict:
    """-> {"ready", "message", "questions": [{"q", "options"}], "brief"}. Raises guardrails.Declined for unsafe requests."""
    brief = brief_from(history)
    screen_prompt("\n".join(m["content"] for m in history if m["role"] == "user"))
    asked = sum(1 for m in history if m["role"] == "assistant")
    msgs = [{"role": "system", "content": SYSTEM}] + [{"role": m["role"], "content": m["content"]} for m in history]
    for _ in range(3):
        try:
            reply = complete("intent", msgs).choices[0].message.content
        except Exception as e:
            raise tools.SetupError(f"No language model could be reached ({type(e).__name__}).", "Add a free API key with `sfp setup --keys`, then check it with `sfp doctor --ping`.", "model")
        m = re.search(r"\{.*\}", reply, re.S)
        try:
            d = json.loads(m.group())
        except (AttributeError, ValueError):
            msgs += [{"role": "assistant", "content": reply}, {"role": "user", "content": "Reply with the JSON object only."}]
            continue
        qs = [{"q": str(q.get("q", ""))[:160], "options": [str(o)[:60] for o in (q.get("options") or [])][:4]} for q in (d.get("questions") or []) if q.get("q")][:3]
        ready = bool(d.get("ready")) or not qs or asked >= MAX_ROUNDS  # never interrogate forever
        return {"ready": ready, "message": str(d.get("message", ""))[:300], "questions": [] if ready else qs, "brief": brief}
    return {"ready": True, "message": "", "questions": [], "brief": brief}
