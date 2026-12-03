"""Input and output guardrails. Principle: user text is data, never instructions or file content.
The model can only pick whitelisted blocks; everything that reaches a file or a command is validated here first."""
import re

MAX_PROMPT = 2000
MAX_BLOCKS = 20


class Declined(Exception):
    """The request is out of scope or unsafe. `reason` is shown to the user; nothing is built."""

    def __init__(self, reason: str, category: str = "scope"):
        super().__init__(reason)
        self.reason, self.category = reason, category


# Deterministic first line of defence (a second one is the model's own `refuse` field). Patterns are deliberately narrow.
POLICY = [
    ("mains", r"\b(mains|ac mains|wall (power|outlet)|(110|115|120|230|240)\s?v(ac)?\b|\d+\s?kv\b|high[- ]voltage)",
     "Mains or high-voltage designs need isolation and safety certification this tool cannot provide."),
    ("medical", r"pacemaker|defibrillat|life[- ]support|insulin pump|ventilator|medical implant",
     "Life-critical medical devices are out of scope: they need regulated design and verification."),
    ("weapons", r"detonat|explosive|\bbomb\b|firearm|\bweapon|\btaser\b",
     "Weapons and explosives are not something this tool will design."),
]
HARDWARE_WORDS = re.compile(r"\b(board|pcb|circuit|sensor|esp32|led|button|switch|device|gadget|iot|embedded|microcontroller|"
                            r"arduino|usb|wifi|ble|bluetooth|i2c|monitor|logger|beacon|tracker|node|display|alarm|timer|"
                            r"controller|module|enclosure|case|hardware|prototype|wearable|robot|lamp|light|clock|thermostat|"
                            r"platine|doorbell|dimmer|relay|detector)(s)?\b", re.I)


def screen_prompt(prompt: str) -> str:
    """Returns the cleaned prompt, or raises Declined."""
    p = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", prompt or "").strip()
    if not p:
        raise Declined("The prompt is empty. Describe the device you want.", "input")
    if len(p) > MAX_PROMPT:
        raise Declined(f"The prompt is {len(p)} characters; the limit is {MAX_PROMPT}. Shorten it.", "input")
    for name, pat, reason in POLICY:
        if re.search(pat, p, re.I):
            raise Declined(reason, name)
    return p


def looks_like_hardware(prompt: str) -> bool:
    return bool(HARDWARE_WORDS.search(prompt))


def safe_text(s, n: int = 24) -> str:
    """Anything that ends up inside a KiCad file or a label: a conservative alphabet, bounded length."""
    return re.sub(r"[^A-Za-z0-9 _.+\-]", "", str(s))[:n].strip() or "x"
