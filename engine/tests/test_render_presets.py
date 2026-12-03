import pytest

from hwagent import render as R
from hwagent.blocks import esp32_sensor_node

GEOM = {"outline": [0, 0, 50, 40], "thickness": 1.6,
        "parts": [{"ref": "J1", "fp": "USB_C_Receptacle_X", "x0": 20, "x1": 30, "y0": 31, "y1": 40},
                  {"ref": "U2", "fp": "ESP32-C3-WROOM-02", "x0": 10, "x1": 40, "y0": 0, "y1": 20}]}


def test_hex_to_linear():
    assert R.hex_to_linear("#ffffff") == (1.0, 1.0, 1.0)
    assert R.hex_to_linear("000000") == (0.0, 0.0, 0.0)
    assert 0 < R.hex_to_linear("#808080")[0] < 0.5  # sRGB mid-grey is darker in linear light


def test_finish_needs_color_when_custom():
    with pytest.raises(ValueError, match="needs a color"):
        R.finish_spec("glossy_color", None)
    assert R.finish_spec("matte_color", "#c0392b")["base_kind"] == "matte"
    assert R.finish_spec("graphite_smoked", "#ff0000")["lid_kind"] == "smoked"  # colour recolours the base only
    with pytest.raises(ValueError, match="unknown finish"):
        R.finish_spec("gold", None)


def test_closeup_targets_connectors_not_antenna():
    d = esp32_sensor_node()
    v = R.resolve_views(["hero", "closeup"], GEOM, d, (55, 49, 18))
    assert [x["name"] for x in v] == ["hero", "closeup_J1"]  # U2 is edge-pinned but has an antenna: no close-up
    c = v[1]
    assert c["az"] == 0 and abs(c["focus"][0]) < 1e-6 and c["focus"][1] == pytest.approx(-(35.5 - 20))  # bottom edge, centred


def test_unknown_options_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown view"):
        R.resolve_views(["sideways"], GEOM, None, (1, 1, 1))
    for kw, msg in (({"light": "disco"}, "unknown light"), ({"bg": "red"}, "unknown background"),
                    ({"quality": "ultra"}, "unknown quality")):
        with pytest.raises(ValueError, match=msg):
            R.render(tmp_path / "x", tmp_path / "b", tmp_path / "l", GEOM, 5, (1, 1, 1), tmp_path, **kw)


def test_family_name_expands_to_every_colour():
    from hwagent import render
    got = render.expand_finishes(["frosted", "glass_clear", "aluminum"])
    assert got[:3] == ["frosted_white", "frosted_smoke", "frosted_green"]
    assert "glass_clear" in got and "aluminium_black" in got and len(got) == len(set(got))
    assert render.expand_finishes(["nonsense"]) == ["nonsense"]  # unknown names still reach validation


def test_material_without_colour_renders_every_colour():
    from hwagent import render
    assert render.widen_to_families(["frosted_white", "frosted_smoke"], "frosted enclosure") == ["frosted_white", "frosted_smoke", "frosted_green"]
    assert render.widen_to_families(["plastic_red"], "a red plastic case") == ["plastic_red"]
