import pytest

from hwagent import costing, solver
from hwagent.blocks import assemble, esp32_sensor_node
from hwagent.cache import Cache
from hwagent.suppliers import Part


def part(mpn, price, stock=100000, lib="basic"):
    return Part("jlc", "C" + mpn, mpn, "m", "d", stock, [(1, price), (100, price / 2)], extra={"library": lib})


def fake_candidates(table, seen=None):
    def f(query, need, cache, offline=False):
        if seen is not None:
            seen.append((query, need))
        v = table(query) if callable(table) else table.get(query)
        if isinstance(v, Exception):
            raise v
        return [v] if v else []
    return f


def test_identical_parts_are_grouped_and_power_flags_are_not_parts():
    d = esp32_sensor_node()
    g = costing.bom_groups(d)
    assert sum(x["qty"] for x in g) == len(d.components)  # no power flags in this IR; every component counted once
    tens = [x for x in g if x["value"] == "10k"]
    assert len(tens) == 1 and tens[0]["qty"] == 4 and tens[0]["query"] == "10k 0603 resistor"


@pytest.mark.parametrize("ref,expected", [("J1", "USB4125"), ("SW1", "PTS810"), ("J3", "2.54mm 1x4P"), ("U1", "AMS1117-3.3"), ("D?", None)])
def test_queries_are_specific(ref, expected):
    d = assemble("t", [("usb_c_power", {}), ("ldo_3v3", {}), ("esp32c3_core", {}), ("i2c_header", {}), ("status_led", {})])
    c = next((c for c in d.components if c.ref == ref), None) or next(c for c in d.components if c.symbol == "Device:LED")
    q = costing.query_for(c)
    assert (expected is None and q == "green 0603 LED".replace("green", c.value)) or q == expected


def test_totals_extended_fee_and_missing_parts(monkeypatch):
    d = assemble("t", [("usb_c_power", {}), ("ldo_3v3", {}), ("esp32c3_core", {})])
    table = lambda q: part("EXT", 1.0, lib="expand") if "ESP32" in q else (None if "USB" in q else part("BASIC", 0.1))
    monkeypatch.setattr(solver, "candidates", fake_candidates(table))
    b = costing.price_bom(d, Cache(":memory:"))
    assert b["extended_parts"] == 1 and b["unpriced"] == 1
    assert any("no in-stock match" in " ".join(l["flags"]) for l in b["lines"])
    base = sum((l["unit"].get(1) or 0) * l["qty"] for l in b["lines"])
    assert b["per_board"][1] == pytest.approx(base + costing.JLC_EXTENDED_FEE, abs=0.01)  # fee once at 1 board
    assert b["per_board"][100] < b["per_board"][1]  # price breaks and the fee spread over more boards


def test_a_failing_lookup_degrades_the_estimate_not_the_run(monkeypatch):
    monkeypatch.setattr(solver, "candidates", fake_candidates(lambda q: ConnectionError("offline")))
    b = costing.price_bom(esp32_sensor_node(), Cache(":memory:"))
    assert b["unpriced"] == len(b["lines"]) and all("lookup failed (ConnectionError)" in l["flags"][0] for l in b["lines"])
    assert "could not be priced" in costing.markdown({"bom": b})


def test_enclosure_material_cost_math():
    o = {x["option"]: x for x in costing.enclosure_options(20000, 10000)}  # 30 cm3 solid
    assert o["3D printed PLA"]["grams"] == pytest.approx(30 * 0.25 * 1.24, abs=0.05)
    assert o["3D printed PLA"]["material_usd"] == pytest.approx(o["3D printed PLA"]["grams"] / 1000 * 20.0, abs=0.01)
    assert o["3D printed resin (SLA)"]["grams"] == pytest.approx(30 * 1.10, abs=0.05)  # resin is solid


def test_markdown_labels_it_an_estimate(monkeypatch):
    monkeypatch.setattr(solver, "candidates", fake_candidates(lambda q: part("X", 0.5)))
    md = costing.markdown(costing.estimate(esp32_sensor_node(), 20000, 10000, Cache(":memory:")))
    assert "estimate, not a quote" in md and "Excludes PCB fabrication" in md and "3D printed PETG" in md and "CNC aluminium is not priced" in md


@pytest.mark.skipif(not __import__("hwagent.tools", fromlist=["x"]).available("kicad"), reason="KiCad not installed")
def test_pipeline_survives_a_cost_failure(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from hwagent import pipeline as PL
    monkeypatch.setattr(costing, "estimate", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("supplier layout changed")))
    logs = []
    good = '{"required_interfaces":[],"name":"n","summary":"s","render":{"finishes":["plastic_white"]},"blocks":[{"id":"usb_c_power"},{"id":"ldo_3v3"},{"id":"esp32c3_core"}]}'
    llm = lambda stage, msgs, **kw: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=good))])
    res = PL.run("sensor", tmp_path, complete=llm, gallery="none", route=False, log=logs.append)
    assert res.cost is None and any("cost estimate skipped" in l for l in logs) and res.report.exists()
