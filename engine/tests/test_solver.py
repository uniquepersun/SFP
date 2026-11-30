from types import SimpleNamespace

from hwagent import llm, solver
from hwagent.cache import Cache
from hwagent.report import markdown
from hwagent.spec import Block, Spec, parse_intent
from hwagent.suppliers import Part


def P(mpn, price, stock=1000, lib="basic"):
    return Part("jlc", "C" + mpn, mpn, "m", "d", stock, [(1, price)], extra={"library": lib})


def spec(budget=None):
    return Spec(summary="t", budget_usd=budget, blocks=[Block(role="mcu", query="mcu"), Block(role="ldo", query="ldo")])


def fake(monkeypatch, table):
    monkeypatch.setattr(solver, "candidates", lambda q, need, c, offline=False:
                        sorted([p for p in table[q] if p.stock >= need], key=lambda p: solver._score(p, need)))


def test_prefers_basic_then_price(monkeypatch):
    fake(monkeypatch, {"mcu": [P("A", 1.0, lib="expand"), P("B", 2.0)], "ldo": [P("L", 0.1)]})
    ls = solver.solve(spec(), Cache(":memory:"))
    assert ls[0].part.mpn == "B" and abs(solver.total(ls) - 2.1) < 1e-9


def test_budget_swaps_and_flags_missing(monkeypatch):
    fake(monkeypatch, {"mcu": [P("B", 2.0), P("C", 1.0, lib="expand")], "ldo": []})
    ls = solver.solve(spec(budget=1.5), Cache(":memory:"))
    assert ls[0].part.mpn == "C" and ls[1].part is None
    assert "no in-stock" in ls[1].flags[0]
    assert "| ldo |" in markdown(spec(), ls)


def test_parse_intent_strips_fences(monkeypatch):
    reply = '```json\n{"summary":"s","blocks":[{"role":"mcu","query":"RP2040","qty":1}]}\n```'
    monkeypatch.setattr(llm, "complete", lambda *a, **k: SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=reply))]))
    s = parse_intent("p", budget=5, quantity=3)
    assert s.blocks[0].query == "RP2040" and s.budget_usd == 5 and s.quantity == 3


def test_exact_mpn_beats_cheaper_fuzzy(monkeypatch):
    from hwagent import suppliers
    sup = type("S", (), {"configured": lambda s: True,
                         "search": lambda s, q, c, limit, offline: [P("RP2040-Zero", 0.5), P("RP2040", 1.0)]})()
    monkeypatch.setattr(solver, "ALL", [sup])
    assert [p.mpn for p in solver.candidates("RP2040", 1, Cache(":memory:"))] == ["RP2040"]
