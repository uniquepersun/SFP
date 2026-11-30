"""Golden product: ESP32-C3 sensor node must stay ERC/DRC clean end to end."""
import pytest

from hwagent import erc, kicad_sch, pcb
from hwagent.blocks import esp32_sensor_node

pytestmark = pytest.mark.skipif(not erc.Path(erc.KICAD_CLI).exists(), reason="KiCad not installed")


def test_extends_symbol_flattens():
    block, pins, types = kicad_sch.load_symbol("Regulator_Linear:AMS1117-3.3")
    assert set(pins) == {"1", "2", "3"} and '(symbol "Regulator_Linear:AMS1117-3.3"' in block
    assert '"AMS1117-3.3_1_1"' in block  # unit sub-symbol renamed to the child


def test_node_schematic_erc_no_errors(tmp_path):
    d = esp32_sensor_node()
    assert d.lonely_nets() == []
    errs = [v for v in erc.run_erc(kicad_sch.write(d, tmp_path / "n.kicad_sch")) if v["severity"] == "error"]
    assert errs == []


def test_unused_power_pin_not_auto_ignored(tmp_path):
    d = esp32_sensor_node()
    u2 = next(c for c in d.components if c.ref == "U2")
    del u2.pins["1"]  # drop the 3V3 supply pin: must still be an ERC error
    errs = [v for v in erc.run_erc(kicad_sch.write(d, tmp_path / "n.kicad_sch")) if v["severity"] == "error"]
    assert errs


@pytest.mark.skipif(not pcb.FREEROUTING.exists() or pcb.FREEROUTING.stat().st_size != 66225929, reason="Freerouting jar missing")
def test_node_pcb_routes_clean(tmp_path):
    p = pcb.route(pcb.build_pcb(esp32_sensor_node(), tmp_path / "n.kicad_pcb"))
    assert [v for v in pcb.run_drc(p) if v["severity"] == "error"] == []
