import json
from types import SimpleNamespace

import pytest

from hwagent import tools

from hwagent import architect as A
from hwagent import erc, pcb
from hwagent import pipeline as PL
from hwagent import render as R

GOOD = {"required_interfaces": [], "name": "Desk Sensor!", "summary": "USB ESP32 sensor with a status LED and a button",
        "blocks": [{"id": "usb_c_power"}, {"id": "ldo_3v3"}, {"id": "esp32c3_core"}, {"id": "i2c_header"},
                   {"id": "status_led", "params": {"label": "green"}}, {"id": "user_button"}],
        "render": {"finishes": ["frosted_green"], "views": ["hero"]}, "notes": ["no battery support"]}


class FakeLLM:
    """Stands in for the model: replays canned replies and records what it was asked."""
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, stage, messages, **kw):
        self.calls.append((stage, [m["content"] for m in messages]))
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=r if isinstance(r, str) else json.dumps(r)))])


def test_architect_builds_a_design_from_a_valid_reply():
    arch, design = A.architect("a sensor", FakeLLM(GOOD))
    assert arch.name == "desk_sensor" and design.name == "desk_sensor"  # slugged
    assert {"LED1", "BTN1"} <= {n for c in design.components for n in c.pins.values()}


@pytest.mark.parametrize(("shape", "ratio"), [("wide", 1.8), ("tall", 0.65)])
def test_sensor_and_form_factor_reach_design_ir(shape, ratio):
    blocks = GOOD["blocks"][:3] + [{"id": "user_button"}] * 6
    blocks += [{"id": "board_temperature"}, {"id": "analog_sensor_header"}]
    _, design = A.architect("sensor board", FakeLLM({**GOOD, "blocks": blocks, "form_factor": shape}))
    assert design.aspect_ratio == ratio
    mcu = next(c for c in design.components if c.symbol.startswith("RF_Module:"))
    assert mcu.pins["15"] == "TEMP_ADC" and mcu.pins["17"] == "SENSOR_ADC"
    assert any(c.symbol == "Device:Thermistor_NTC" for c in design.components)
    assert any(c.value == "Analog sensor" and c.pins["3"] == "SENSOR_ADC" for c in design.components)


def test_model_revises_controller_for_wired_usb():
    usb = {**GOOD, "required_interfaces": ["native_usb"]}
    llm = FakeLLM(usb, {**usb, "blocks": [{"id": "pico_core"}, {"id": "user_button"}]})
    arch, design = A.architect("wired USB shortcut button", llm)
    assert arch.blocks[0].id == "pico_core"
    assert design.components[0].symbol == "MCU_Module:RaspberryPi_Pico"
    assert "cannot provide" in llm.calls[1][1][-1]


def test_fenced_json_with_chatter_is_accepted():
    arch, _ = A.architect("x", FakeLLM("Sure! ```json\n" + json.dumps(GOOD) + "\n``` hope that helps"))
    assert arch.summary.startswith("USB ESP32")


def test_errors_are_fed_back_and_the_model_gets_to_fix_them():
    bad = {**GOOD, "blocks": [{"id": "usb_c_power"}, {"id": "warp_drive"}, {"id": "esp32c3_core"}]}
    llm = FakeLLM(bad, GOOD)
    arch, _ = A.architect("x", llm)
    assert len(llm.calls) == 2 and arch.blocks
    feedback = llm.calls[1][1][-1]
    assert "warp_drive" in feedback and "Available" in feedback  # the model is told what exists


def test_missing_dependency_is_fed_back():
    llm = FakeLLM({**GOOD, "blocks": [{"id": "esp32c3_core"}]}, GOOD)
    A.architect("x", llm)
    assert "needs net 3V3" in llm.calls[1][1][-1]


def test_omitted_named_material_goes_back_to_model():
    llm = FakeLLM({**GOOD, "render": None}, {**GOOD, "render": {"finishes": ["plastic_white"]}})
    arch, _ = A.architect("white plastic enclosure", llm)
    assert arch.render.finishes == ["plastic_white"]
    assert "selected no finish" in llm.calls[1][1][-1]


def test_unknown_render_names_are_rejected_then_fixed():
    llm = FakeLLM({**GOOD, "render": {"finishes": ["gold_plated"]}}, {**GOOD, "render": {"finishes": ["aluminium_black"], "views": ["top"]}})
    arch, _ = A.architect("black aluminium case", llm)
    assert arch.render.finishes == ["aluminium_black"] and "gold_plated" in llm.calls[1][1][-1]


def test_gives_up_after_retries_with_the_last_error():
    llm = FakeLLM("not json at all")
    with pytest.raises(RuntimeError, match="no JSON"):
        A.architect("x", llm, retries=2)
    assert len(llm.calls) == 3


def test_prompt_shows_the_model_the_catalog():
    llm = FakeLLM(GOOD)
    A.architect("x", llm)
    system = llm.calls[0][1][0]
    assert "status_led" in system and "glass_clear" in system and "corner_fr" in system


# ---- pipeline (real KiCad + CadQuery; renders are captured, not run)
needs_kicad = pytest.mark.skipif(not tools.available("kicad"), reason="KiCad not installed")


@needs_kicad
def test_pipeline_runs_every_stage_and_writes_a_report(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(R, "gallery", lambda *a, **k: seen.update(k) or (tmp_path / "renders" / "index.html"))
    res = PL.run("sensor", tmp_path, complete=FakeLLM(GOOD), gallery="full", route=False, log=lambda m: None)
    assert (tmp_path / "architecture.json").exists() and (tmp_path / "desk_sensor.kicad_pcb").exists()
    assert (tmp_path / "desk_sensor_base.step").exists() and res.case["interference_mm3"] < 0.01
    report = (tmp_path / "report.md").read_text()
    assert "status_led" in report and "no battery support" in report and "Engineering review" in report
    assert seen["views"] == ["hero"] and list(seen["variants"]) == ["frosted_green"] and seen["quality"] == "preview"


@needs_kicad
def test_a_requested_look_limits_the_gallery(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(R, "gallery", lambda *a, **k: seen.update(k) or tmp_path / "i.html")
    asked = {**GOOD, "render": {"finishes": ["aluminium_black", "plastic_red"], "views": ["top", "front"], "bg": "white"}}
    PL.run("black or red", tmp_path, complete=FakeLLM(asked), gallery="full", route=False, log=lambda m: None)
    assert list(seen["variants"]) == ["aluminium_black", "plastic_red"] and seen["views"] == ["top", "front"] and seen["bg"] == "white"


@needs_kicad
def test_declining_a_checkpoint_stops_the_run(tmp_path):
    with pytest.raises(PL.PipelineError, match="architecture checkpoint"):
        PL.run("x", tmp_path, auto=False, confirm=lambda m: False, complete=FakeLLM(GOOD), gallery="none", route=False, log=lambda m: None)
    assert not (tmp_path / "desk_sensor.kicad_sch").exists()  # nothing built past the checkpoint


@needs_kicad
@pytest.mark.skipif(not tools.available("freerouting", "java"), reason="Freerouting jar missing")
def test_pipeline_routes_clean_end_to_end(tmp_path):
    res = PL.run("sensor", tmp_path, complete=FakeLLM(GOOD), gallery="none", route=True, log=lambda m: None)
    assert not [v for v in res.drc if v["severity"] == "error"] and res.report.exists()
