import json
from pathlib import Path

import pytest

from hwagent import tools

from hwagent import blocks, erc, kicad_sch
from hwagent.blocks import assemble, esp32_sensor_node

CORE = [("usb_c_power", {}), ("ldo_3v3", {}), ("esp32c3_core", {})]


def test_reproduces_committed_golden_design():
    golden = json.loads((Path(__file__).parent.parent / "examples" / "esp32_node.json").read_text())
    assert json.loads(esp32_sensor_node().model_dump_json()) == golden


def test_peripherals_get_distinct_free_gpios():
    d = assemble("t", CORE + [("status_led", {"label": "g"}), ("status_led", {"label": "r"}), ("user_button", {})])
    mcu = next(c for c in d.components if c.ref == "U2")
    nets = {n: p for p, n in mcu.pins.items()}
    assert {"LED1", "LED2", "BTN1"} <= set(nets) and len({nets["LED1"], nets["LED2"], nets["BTN1"]}) == 3
    reserved = {"1", "9", "19", "2", "8", "7", "16", "3", "4", "11", "12"}  # 3V3/GND, EN, strapping, I2C, UART
    assert all(nets[n] not in reserved for n in ("LED1", "LED2", "BTN1"))
    assert len({c.ref for c in d.components}) == len(d.components)  # refs stay unique across blocks


def test_gpio_exhaustion_is_an_actionable_error():
    with pytest.raises(ValueError, match="no free GPIO"):
        assemble("t", CORE + [("status_led", {})] * 9)


@pytest.mark.parametrize("items,msg", [
    ([("flux_capacitor", {})], "unknown block 'flux_capacitor'. Available"),
    ([("esp32c3_core", {})], "needs net 3V3 first"),
    (CORE + [("usb_c_power", {})], "only be used once"),
    ([("usb_c_power", {}), ("ldo_3v3", {})], "no MCU block"),
])
def test_assembly_errors_say_what_to_fix(items, msg):
    with pytest.raises(ValueError, match=msg):
        assemble("t", items)


def test_catalog_text_lists_every_block():
    text = blocks.catalog_text()
    assert all(k in text for k in blocks.BLOCKS)


@pytest.mark.skipif(not tools.available("kicad"), reason="KiCad not installed")
def test_led_and_button_board_is_erc_clean(tmp_path):
    d = assemble("t", CORE + [("i2c_header", {}), ("status_led", {}), ("status_led", {}), ("user_button", {})])
    errs = [v for v in erc.run_erc(kicad_sch.write(d, tmp_path / "t.kicad_sch")) if v["severity"] == "error"]
    assert errs == [], errs


def test_pico_uses_its_own_supply_and_peripheral_pins():
    design = assemble("pico", [(bid, {}) for bid in (
        "pico_core", "i2c_header", "status_led", "user_button", "board_temperature", "analog_sensor_header")])
    pico = design.components[0]
    assert pico.symbol == "MCU_Module:RaspberryPi_Pico"
    assert {pad: pico.pins[pad] for pad in ("1", "2", "6", "7", "31", "32", "36")} == {
        "1": "LED1", "2": "BTN1", "6": "SDA", "7": "SCL", "31": "TEMP_ADC", "32": "SENSOR_ADC", "36": "3V3"}
    with pytest.raises(ValueError, match="onboard USB"):
        assemble("mixed", CORE + [("pico_core", {})])
