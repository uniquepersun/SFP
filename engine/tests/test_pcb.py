import pytest

from hwagent import erc, pcb
from test_schematic import led_board

pytestmark = pytest.mark.skipif(not erc.Path(erc.KICAD_CLI).exists(), reason="KiCad not installed")


def test_build_has_only_unrouted_errors(tmp_path):
    v = pcb.run_drc(pcb.build_pcb(led_board(), tmp_path / "led.kicad_pcb"))
    assert [x["type"] for x in v] == ["unconnected_items"] * 3  # VIN, GND, LED_A; no clearance/outline errors


def test_missing_footprint_rejected(tmp_path):
    d = led_board()
    d.components[1].footprint = "Resistor_SMD:Nope"
    with pytest.raises(RuntimeError, match="not found"):
        pcb.build_pcb(d, tmp_path / "x.kicad_pcb")


@pytest.mark.skipif(not pcb.FREEROUTING.exists() or pcb.FREEROUTING.stat().st_size != 66225929, reason="Freerouting jar missing")
def test_routes_clean(tmp_path):
    p = pcb.route(pcb.build_pcb(led_board(), tmp_path / "led.kicad_pcb"))
    assert pcb.run_drc(p) == []


def test_build_cli(tmp_path):
    from typer.testing import CliRunner

    from hwagent.cli import app
    r = CliRunner().invoke(app, ["build", "examples/led.json", "--out", str(tmp_path)])
    assert (tmp_path / "led.kicad_sch").exists() and (tmp_path / "led.kicad_pcb").exists()
    assert r.exit_code == 1 and "3 error(s)" in r.output  # unrouted without --route


def test_outline_is_even_margin(tmp_path):
    import subprocess
    p = pcb.build_pcb(led_board(), tmp_path / "led.kicad_pcb")
    code = ("import pcbnew,sys;b=pcbnew.LoadBoard(sys.argv[1]);mm=pcbnew.ToMM;"
            "e=[d for d in b.GetDrawings() if d.GetLayer()==pcbnew.Edge_Cuts];"
            "x=[mm(q) for d in e for q in (d.GetStart().x,d.GetEnd().x)];"
            "f=[f.GetBoundingBox(False) for f in b.GetFootprints()];"
            "print(min(x)-min(mm(g.GetX()) for g in f), max(x)-max(mm(g.GetRight()) for g in f))")
    out = subprocess.run([pcb.KICAD_PY, "-c", code, str(p)], capture_output=True, text=True).stdout.split()[-2:]
    left, right = map(float, out)
    assert abs(left + 3) < 0.2 and abs(right - 3) < 0.2  # MARGIN = 3 mm each side
