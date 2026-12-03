import pytest

from hwagent import tools

from hwagent import erc, kicad_sch
from hwagent.ir import Component, Design

pytestmark = pytest.mark.skipif(not tools.available("kicad"), reason="KiCad not installed")


def led_board():
    return Design(name="led", power_nets=["VIN", "GND"], components=[
        Component(ref="J1", symbol="Connector:Conn_01x02_Pin",
                  footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", pins={"1": "VIN", "2": "GND"}),
        Component(ref="R1", symbol="Device:R", value="1k", footprint="Resistor_SMD:R_0603_1608Metric",
                  pins={"1": "VIN", "2": "LED_A"}),
        Component(ref="D1", symbol="Device:LED", value="green", footprint="LED_SMD:LED_0603_1608Metric",
                  pins={"2": "LED_A", "1": "GND"}),
    ])


def test_led_board_erc_clean(tmp_path):
    p = kicad_sch.write(led_board(), tmp_path / "led.kicad_sch")
    errs = [v for v in erc.run_erc(p) if v["severity"] == "error"]
    assert errs == [], errs


def test_wrong_pin_rejected(tmp_path):
    d = Design(name="x", components=[Component(ref="R1", symbol="Device:R", pins={"9": "A"})])
    with pytest.raises(KeyError):
        kicad_sch.write(d, tmp_path / "x.kicad_sch")


def test_lonely_net_detected():
    assert led_board().lonely_nets() == []
    d = Design(name="x", components=[Component(ref="R1", symbol="Device:R", pins={"1": "A", "2": "B"})])
    assert d.lonely_nets() == ["A", "B"]


def test_erc_catches_unconnected_pin(tmp_path):
    d = led_board()
    d.components[2].pins = {"2": "LED_A"}
    types = {v["type"] for v in erc.run_erc(kicad_sch.write(d, tmp_path / "bad.kicad_sch"))}
    assert "pin_not_connected" in types
