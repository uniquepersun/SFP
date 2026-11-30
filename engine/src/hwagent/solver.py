"""Stage 3: pick one part per block against stock and budget; emit BOM, cost and risk flags."""
from dataclasses import dataclass, field

from .cache import Cache
from .spec import Spec
from .suppliers import ALL, Part

LOW_STOCK_X = 10  # flag when stock < this many times the need
JLC_EXTENDED_FEE = 3.0  # per unique extended part per assembly order (approx; verify at order time)


@dataclass
class Line:
    role: str
    part: Part | None
    qty: int
    unit: float = 0.0
    alternates: list[Part] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def total(self) -> float:
        return self.unit * self.qty


def _need(spec: Spec, qty: int) -> int:
    return qty * spec.quantity


def _score(p: Part, need: int) -> tuple:
    # basic JLC parts (no fee) first, then cheaper unit price at the needed quantity
    return (p.extra.get("library") == "expand", p.price_at(need) or 1e9)


def candidates(query: str, need: int, cache: Cache, offline: bool = False) -> list[Part]:
    out = []
    for s in ALL:
        if not s.configured():
            continue
        try:
            out += s.search(query, cache, limit=8, offline=offline)
        except Exception:
            continue  # one supplier down must not sink the plan; `hw doctor` shows which
    ok = [p for p in out if p.stock >= need and p.price_at(need) is not None]
    q = query.lower()
    exact = [p for p in ok if q in (p.mpn.lower(), p.sku.lower())]
    # shortcut: an exact MPN/SKU hit beats cheaper fuzzy matches (dev boards, variants); generic queries have none
    return sorted(exact or ok, key=lambda p: _score(p, need))


def solve(spec: Spec, cache: Cache, offline: bool = False) -> list[Line]:
    lines = []
    for b in spec.blocks:
        need = _need(spec, b.qty)
        cands = candidates(b.query, need, cache, offline)
        if not cands:
            lines.append(Line(b.role, None, need, flags=[f"no in-stock part found for '{b.query}'"]))
            continue
        best = cands[0]
        ln = Line(b.role, best, need, best.price_at(need), cands[1:4])
        if best.stock < need * LOW_STOCK_X:
            ln.flags.append(f"low stock ({best.stock})")
        if best.extra.get("library") == "expand":
            ln.flags.append("JLC extended part (setup fee)")
        lines.append(ln)
    _fit_budget(spec, lines)
    return lines


def total(lines: list[Line]) -> float:
    return sum(l.total for l in lines)


def _fit_budget(spec: Spec, lines: list[Line]) -> None:
    """Greedy: while over budget, swap the line with the biggest saving to its cheaper alternate."""
    if spec.budget_usd is None:
        return
    while total(lines) > spec.budget_usd:
        best = None
        for l in lines:
            for a in l.alternates:
                u = a.price_at(l.qty)
                if u is not None and l.unit - u > 1e-9 and (best is None or l.total - u * l.qty > best[0]):
                    best = (l.total - u * l.qty, l, a, u)
        if not best:
            for l in lines[:1]:
                l.flags.append(f"over budget: ${total(lines):.2f} > ${spec.budget_usd:.2f}, no cheaper alternates")
            return
        _, l, a, u = best
        l.alternates = [x for x in l.alternates if x is not a] + ([l.part] if l.part else [])
        l.part, l.unit = a, u
        l.flags.append("swapped to cheaper part to fit budget")
