"""Write a KiCad schematic from the IR. Symbols come from KiCad's own libraries; pins join via net labels."""
import re
import uuid
from pathlib import Path

from . import tools
from .ir import Design

_PIN = re.compile(r'\(pin\s+(\S+)\s+\S+\s*\(at\s+([-\d.]+)\s+([-\d.]+)\s+[-\d.]+\).*?\(number\s+"([^"]+)"', re.S)
_cache: dict[str, tuple[str, dict[str, tuple[float, float]], dict[str, str]]] = {}


def _extract(text: str, name: str) -> str:
    m = re.search(rf'\n\t\(symbol "{re.escape(name)}"', text)
    if not m:
        raise KeyError(f"symbol {name} not found")
    i, depth, instr = text.index("(", m.start()), 0, False
    for j in range(i, len(text)):
        ch = text[j]
        if ch == '"' and text[j - 1] != "\\":
            instr = not instr
        elif not instr:
            depth += (ch == "(") - (ch == ")")
            if depth == 0:
                return text[i:j + 1]
    raise ValueError(f"unbalanced symbol {name}")


def load_symbol(sym: str) -> tuple[str, dict[str, tuple[float, float]], dict[str, str]]:
    """-> (symbol block renamed to 'Lib:Name', pin number -> (x, y) offset in symbol coords, pin number -> type)."""
    if sym in _cache:
        return _cache[sym]
    lib, name = sym.split(":")
    text = (tools.kicad_symbols() / f"{lib}.kicad_sym").read_text()
    block = _extract(text, name)
    ext = re.search(r'\(extends "([^"]+)"\)', block)
    if ext:  # flatten: take the base symbol, renamed to the child, with the child's Value
        base = ext.group(1)
        value = re.search(r'\(property "Value" "([^"]*)"', block)
        block = _extract(text, base).replace(f'(symbol "{base}"', f'(symbol "{name}"', 1).replace(f'"{base}_', f'"{name}_')
        if value:
            block = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{value.group(1)}"', block, count=1)
    found = _PIN.findall(block)
    pins = {num: (float(x), float(y)) for _, x, y, num in found}
    types = {num: t for t, _, _, num in found}
    out = block.replace(f'(symbol "{name}"', f'(symbol "{sym}"', 1)
    _cache[sym] = (out, pins, types)
    return _cache[sym]


def _id() -> str:
    return str(uuid.uuid4())


def write(design: Design, path: Path) -> Path:
    root = _id()
    syms, body, flagged = {}, [], set()
    comps = list(design.components)
    n_pins = {}
    placed: list[tuple[str, str, float, float]] = []  # (symbol id, ref, x, y)
    # pwr flags ride along as extra instances
    from .ir import Component
    for k, net in enumerate(design.power_nets):
        comps.append(Component(ref=f"#FLG0{k + 1}", symbol="power:PWR_FLAG", value="PWR_FLAG", pins={"1": net}))
    for i, c in enumerate(comps):
        block, pins, types = load_symbol(c.symbol)
        syms[c.symbol] = block
        x, y = 50.8 + (i % 5) * 50.8, 50.8 + (i // 5) * 40.64
        props = [("Reference", c.ref), ("Value", c.value or c.symbol.split(":")[1]), ("Footprint", c.footprint),
                 ("Datasheet", ""), ("MPN", c.mpn)]
        hide = lambda k: " (hide yes)" if k not in ("Reference", "Value") else ""
        ptxt = "".join(f'\n\t\t(property "{k}" "{v}" (at {x + 3} {y - 3 - 2.5 * j} 0) (effects (font (size 1.27 1.27)){hide(k)}))'
                       for j, (k, v) in enumerate(props))
        pin_ids = "".join(f'\n\t\t(pin "{n}" (uuid "{_id()}"))' for n in pins)
        body.append(f'\t(symbol (lib_id "{c.symbol}") (at {x} {y} 0) (unit 1) (exclude_from_sim no) (in_bom {"no" if c.ref.startswith("#") else "yes"}) '
                    f'(on_board {"no" if c.ref.startswith("#") else "yes"}) (dnp no) (uuid "{_id()}"){ptxt}{pin_ids}\n'
                    f'\t\t(instances (project "{design.name}" (path "/{root}" (reference "{c.ref}") (unit 1)))))')
        for num, net in c.pins.items():
            if num not in pins:
                raise KeyError(f"{c.ref} ({c.symbol}) has no pin {num}")
            px, py = pins[num]
            body.append(f'\t(label "{net}" (at {x + px:g} {y - py:g} 0) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{_id()}"))')
        for num, (px, py) in pins.items():  # shortcut: only spare GPIO-like pins get auto no-connect; power/input stay ERC errors
            pico_unused = c.symbol == "MCU_Module:RaspberryPi_Pico" and num in {"30", "33", "35", "37", "39", "40"}
            if num not in c.pins and (types[num] == "bidirectional" or pico_unused):
                body.append(f'\t(no_connect (at {x + px:g} {y - py:g}) (uuid "{_id()}"))')
    text = (f'(kicad_sch (version 20251028) (generator "hwagent") (generator_version "0.1") (uuid "{root}") (paper "A3")\n'
            f'\t(lib_symbols\n' + "\n".join(syms.values()) + '\n\t)\n' + "\n".join(body) +
            '\n\t(sheet_instances (path "/" (page "1")))\n\t(embedded_fonts no)\n)\n')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path
