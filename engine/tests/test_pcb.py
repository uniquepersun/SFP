import pytest

from hwagent import erc, pcb
from test_schematic import led_board

pytestmark = pytest.mark.skipif(not erc.Path(erc.KICAD_CLI).exists(), reason="KiCad not installed")


def test_build_has_only_unrouted_errors(tmp_path):
    v = [x for x in pcb.run_drc(pcb.build_pcb(led_board(), tmp_path / "led.kicad_pcb")) if x["severity"] == "error"]
    assert [x["type"] for x in v] == ["unconnected_items"] * 3  # VIN, GND, LED_A; no clearance/outline errors


def test_missing_footprint_rejected(tmp_path):
    d = led_board()
    d.components[1].footprint = "Resistor_SMD:Nope"
    with pytest.raises(RuntimeError, match="not found"):
        pcb.build_pcb(d, tmp_path / "x.kicad_pcb")


@pytest.mark.skipif(not pcb.FREEROUTING.exists() or pcb.FREEROUTING.stat().st_size != 66225929, reason="Freerouting jar missing")
def test_routes_clean(tmp_path):
    p = pcb.route(pcb.build_pcb(led_board(), tmp_path / "led.kicad_pcb"))
    assert [v for v in pcb.run_drc(p) if v["severity"] == "error"] == []


def test_build_cli(tmp_path):
    from typer.testing import CliRunner

    from hwagent.cli import app
    r = CliRunner().invoke(app, ["build", "examples/led.json", "--out", str(tmp_path)])
    assert (tmp_path / "led.kicad_sch").exists() and (tmp_path / "led.kicad_pcb").exists()
    assert r.exit_code == 1 and "3 error(s)" in r.output  # unrouted without --route


def test_every_part_inside_outline(tmp_path):
    """Regression: the ESP32 module once hung off the board edge, leaving its pads unroutable."""
    import subprocess

    from hwagent.blocks import esp32_sensor_node
    p = pcb.build_pcb(esp32_sensor_node(), tmp_path / "n.kicad_pcb")
    code = ("import pcbnew,sys;b=pcbnew.LoadBoard(sys.argv[1]);e=b.GetBoardEdgesBoundingBox();"
            "print(all(e.Contains(f.GetBoundingBox(False)) for f in b.GetFootprints()))")
    out = subprocess.run([pcb.KICAD_PY, "-c", code, str(p)], capture_output=True, text=True).stdout.split()
    assert out[-1] == "True"
