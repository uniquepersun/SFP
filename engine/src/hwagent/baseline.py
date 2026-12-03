"""Rule-based architect: no model needed. Two jobs: the degraded-mode fallback when no LLM is reachable, and the baseline
the model is measured against in evals. Keyword rules only, so it is predictable, and honest about what it cannot do."""
import re

from . import render
from .architect import Architecture, BlockUse, RenderPrefs, slug
from .blocks import ESP32C3_GPIO
from .guardrails import Declined, looks_like_hardware

WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
UNSUPPORTED = {"battery": "battery or charging", "lipo": "battery or charging", "solar": "solar charging",
               "motor": "motor drivers", "servo": "servo drivers", "audio": "audio", "speaker": "audio", "microphone": "audio",
               "lora": "LoRa radio", "zigbee": "Zigbee radio", "gps": "GPS", "camera": "camera", "relay": "relays",
               "display": "a display driver (an I2C header is provided)", "screen": "a display driver (an I2C header is provided)"}
FAMILIES = ("glass", "frosted", "aluminium", "plastic")
COLOURS = ("clear", "smoke", "blue", "white", "green", "natural", "black", "bronze", "red")
VIEWS = {"top": "top", "bottom": "bottom", "front": "front", "back": "back", "side": None, "corner": None}


def _count(text: str, noun: str) -> int:
    m = re.search(rf"\b(\d+|{'|'.join(WORDS)})\s+(?:\w+\s+)?{noun}s?\b", text)
    if m:
        v = m.group(1)
        return int(v) if v.isdigit() else WORDS[v]
    return 1 if re.search(rf"\b{noun}", text) else 0


def baseline_architect(prompt: str) -> Architecture:
    t = prompt.lower()
    if not looks_like_hardware(t):
        raise Declined("This does not describe a hardware product I can design.", "scope")
    notes = []
    blocks = [BlockUse(id="usb_c_power"), BlockUse(id="ldo_3v3"), BlockUse(id="esp32c3_core")]
    if re.search(r"i2c|sensor|temperature|humidity|pressure|bme|oled|display|accelerometer|imu|soil|light sensor", t):
        blocks.append(BlockUse(id="i2c_header"))
    free = len(ESP32C3_GPIO)
    leds, buttons = _count(t, "led"), _count(t, "button")
    if re.search(r"\bno (leds?|buttons?)\b|without (an? )?(led|button)", t):
        leds = buttons = 0 if "no led" in t or "without led" in t else leds
    want = min(leds, free), min(buttons, free - min(leds, free))
    if (leds, buttons) != want:
        notes.append(f"asked for {leds} LEDs and {buttons} buttons but only {free} GPIOs are free; built {want[0]} and {want[1]}")
    blocks += [BlockUse(id="status_led", params={"label": "led"}) for _ in range(want[0])]
    blocks += [BlockUse(id="user_button") for _ in range(want[1])]
    for kw, what in UNSUPPORTED.items():
        if kw in t and what not in notes and f"no {what}" not in notes:
            notes.append(f"no block for {what}: not included")
    notes.append("built by the rule-based fallback, not a language model")

    prefs = None
    case_words = re.search(r"\b(case|enclosure|housing|box|shell|body|finish)\b", t)  # a colour only means the case if one of these is present
    fams = [f for f in FAMILIES if f in t or (f == "aluminium" and "aluminum" in t)]
    cols = [c for c in COLOURS if re.search(rf"\b{c}\b", t)] if (case_words or fams) else []  # "a green LED" is not a green case
    views = [v for k, v in VIEWS.items() if v and re.search(rf"\b{k}\b", t)] if re.search(r"\b(view|views|angle|shot)\b", t) else []
    if fams or cols or views:
        gal = render.default_gallery()
        pick = [k for k in gal if (not fams or k.split("_")[0] in fams) and (not cols or k.split("_")[1] in cols)]
        prefs = RenderPrefs(finishes=pick if (fams or cols) and pick else [], views=views)
    name = slug(" ".join(re.findall(r"[a-z0-9]+", t)[:3]))
    return Architecture(name=name, summary=prompt.strip()[:120], blocks=blocks, render=prefs, notes=notes)
