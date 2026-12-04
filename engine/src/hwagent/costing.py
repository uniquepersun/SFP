"""Cost estimate for a design: BOM priced from cached JLC/LCSC data (cheapest in-stock match, basic parts first) at 1/10/100 boards,
plus enclosure material cost for printed options. An ESTIMATE: parts are matched by keyword, prices change, and PCB fabrication,
assembly labour and print time are not priced. Failures (no network, no match) are reported in the result, never raised."""
import re
from collections import OrderedDict

from . import solver
from .cache import Cache
from .ir import Design

QTYS = (1, 10, 100)
JLC_EXTENDED_FEE = solver.JLC_EXTENDED_FEE  # per unique extended part per assembly order
# Assumed retail material prices (USD/kg) and densities (g/cm3): edit here, these are not looked up.
MATERIALS = OrderedDict([("3D printed PLA", (1.24, 20.0)), ("3D printed PETG", (1.27, 22.0)), ("3D printed resin (SLA)", (1.10, 35.0))])
INFILL = 0.25  # fraction of the solid volume that is plastic for FDM; resin is treated as solid


def query_for(c) -> str:
    """A supplier search string for a component: its MPN, or a description built from value, package and kind."""
    if c.mpn:
        return c.mpn
    fp = c.footprint.split(":")[-1]
    m = re.search(r"(0201|0402|0603|0805|1206)", fp)
    pkg = m.group(1) if m else ""
    kind = {"Device:R": "resistor", "Device:C": "capacitor", "Device:LED": "LED", "Device:Thermistor_NTC": "thermistor"}.get(c.symbol)
    if kind:
        return " ".join(x for x in (c.value, pkg, kind) if x)
    if c.symbol.startswith("Switch:"):
        return fp.replace("SW_SPST_", "").replace("SW_", "") or "tactile switch"
    m = re.search(r"PinHeader_1x(\d+)", fp)
    if m:
        return f"2.54mm 1x{int(m.group(1))}P"  # wording that matches JLC straight male headers
    m = re.search(r"USB\d{4}", fp)
    return m.group(0) if m else fp


def bom_groups(design: Design) -> list[dict]:
    """Identical parts (same symbol, value, footprint, MPN) grouped; power flags are not parts."""
    g: "OrderedDict[tuple, dict]" = OrderedDict()
    for c in design.components:
        if c.ref.startswith("#"):
            continue
        k = (c.symbol, c.value, c.footprint, c.mpn)
        e = g.setdefault(k, {"query": query_for(c), "qty": 0, "refs": [], "value": c.value or c.symbol})
        e["qty"] += 1
        e["refs"].append(c.ref)
    return list(g.values())


def price_bom(design: Design, cache: Cache | None = None, offline: bool = False) -> dict:
    cache = cache or Cache()
    lines, extended = [], 0
    for g in bom_groups(design):
        line = {**g, "part": None, "unit": {}, "flags": []}
        try:
            cands = solver.candidates(g["query"], g["qty"], cache, offline)
        except Exception as e:  # network, supplier change: the estimate degrades, the run does not fail
            cands, line["flags"] = [], [f"lookup failed ({type(e).__name__})"]
        if cands:
            p = cands[0]
            line["part"] = {"mpn": p.mpn, "sku": p.sku, "supplier": p.supplier, "stock": p.stock, "library": p.extra.get("library", "")}
            for q in QTYS:
                u = p.price_at(g["qty"] * q)
                line["unit"][q] = u if u is not None else p.prices[-1][1] if p.prices else None
            if p.extra.get("library") == "expand":
                extended += 1
                line["flags"].append("JLC extended part (setup fee)")
            if p.stock < g["qty"] * max(QTYS) * 10:
                line["flags"].append(f"low stock ({p.stock})")
        elif not line["flags"]:
            line["flags"].append("no in-stock match found: not priced")
        lines.append(line)
    per_board = {q: round(sum((l["unit"].get(q) or 0) * l["qty"] for l in lines) + extended * JLC_EXTENDED_FEE / q, 2) for q in QTYS}
    return {"lines": lines, "per_board": per_board, "extended_parts": extended, "unpriced": sum(1 for l in lines if not l["part"]),
            "note": "Estimate from the cheapest in-stock keyword match; verify part numbers before ordering. Excludes PCB fabrication and assembly labour."}


def enclosure_options(base_mm3: float, lid_mm3: float) -> list[dict]:
    """Material-only cost of the two printed parts for each option. Print time, post-processing and shipping are excluded."""
    out = []
    for name, (density, usd_kg) in MATERIALS.items():
        solid_cm3 = (base_mm3 + lid_mm3) / 1000
        cm3 = solid_cm3 * (1.0 if "resin" in name else INFILL)
        grams = cm3 * density
        out.append({"option": name, "grams": round(grams, 1), "material_usd": round(grams / 1000 * usd_kg, 2),
                    "assumption": f"${usd_kg}/kg, {density} g/cm3" + ("" if "resin" in name else f", {int(INFILL * 100)}% infill")})
    return out


def estimate(design: Design, base_mm3: float | None = None, lid_mm3: float | None = None, cache: Cache | None = None, offline: bool = False) -> dict:
    res = {"bom": price_bom(design, cache, offline)}
    if base_mm3 and lid_mm3:
        res["enclosure"] = enclosure_options(base_mm3, lid_mm3)
    return res


def markdown(est: dict) -> str:
    b = est["bom"]
    out = ["## Estimated cost (estimate, not a quote)", "", f"BOM per board (parts only): " + ", ".join(f"**${b['per_board'][q]:.2f}** at {q}" for q in QTYS) +
           f" boards. {b['extended_parts']} JLC extended part(s) add a one-time setup fee of ${JLC_EXTENDED_FEE:.0f} each, included above." +
           (f" **{b['unpriced']} line(s) could not be priced.**" if b["unpriced"] else ""), "",
           "| Qty | Part | Matched | Unit @1 | Flags |", "|---|---|---|---|---|"]
    for l in b["lines"]:
        p = l["part"]
        out.append(f"| {l['qty']} | {l['value']} ({', '.join(l['refs'][:3])}{'...' if len(l['refs']) > 3 else ''}) | {p['mpn'] + ' ' + p['sku'] if p else '-'} | "
                   f"{('$%.4f' % l['unit'][1]) if l['unit'].get(1) is not None else '-'} | {'; '.join(l['flags'])} |")
    if "enclosure" in est:
        out += ["", "Enclosure material cost (print time and shipping excluded):", "", "| Option | Plastic | Material cost | Assumption |", "|---|---|---|---|"]
        out += [f"| {o['option']} | {o['grams']} g | ${o['material_usd']:.2f} | {o['assumption']} |" for o in est["enclosure"]]
    out += ["", b["note"], "CNC aluminium is not priced.", ""]
    return "\n".join(out)
