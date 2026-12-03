import pytest

from hwagent import tools

from hwagent import enclosure, erc, pcb
from hwagent.blocks import esp32_sensor_node

pytestmark = pytest.mark.skipif(not tools.available("kicad"), reason="KiCad not installed")


@pytest.fixture(scope="module")
def board(tmp_path_factory):
    d = esp32_sensor_node()
    return d, enclosure.read_geometry(pcb.build_pcb(d, tmp_path_factory.mktemp("b") / "n.kicad_pcb"))


def test_case_fits_board(board):
    d, g = board
    r = enclosure.build(g, d)
    assert r["interference"]["base"] < 0.01 and r["interference"]["lid"] < 0.01


def test_fit_check_can_fail(board):
    d, g = board
    r = enclosure.build(g, d, enclosure.Params(clearance=-1.0))  # walls cut into the board
    assert r["interference"]["base"] > 1


def _wall_probe_volume(g, d):
    """Material in a small box inside the front wall, in front of the USB-C connector."""
    p = enclosure.Params()
    x0, y0, x1, y1 = g["outline"]
    j1 = next(q for q in g["parts"] if q["ref"] == "J1")
    xc = (j1["x0"] + j1["x1"]) / 2 - (x0 + x1) / 2
    hy = (y1 - y0) / 2 + p.clearance
    z = p.floor + p.standoff + g["thickness"] + 0.3
    probe = enclosure.box(xc - 1, -hy - p.wall + 0.3, z, xc + 1, -hy - 0.3, z + 0.4)
    base = enclosure.build(g, d)["base"]
    return base.intersect(probe).val().Volume() if base.intersect(probe).vals() else 0.0


def test_usb_opening_is_cut(board):
    d, g = board
    assert _wall_probe_volume(g, d) == 0.0  # open in front of the connector
    d.components[0].edge = ""  # J1 no longer edge-pinned: wall stays solid
    try:
        assert _wall_probe_volume(g, d) > 0.3  # outer half of the wall; the inner half is the lid step
    finally:
        d.components[0].edge = "bottom"


def test_case_cli_exports_files(tmp_path):
    import json
    from typer.testing import CliRunner

    from hwagent.cli import app
    d = esp32_sensor_node()
    p = pcb.build_pcb(d, tmp_path / "n.kicad_pcb")
    (tmp_path / "n.json").write_text(d.model_dump_json())
    r = CliRunner().invoke(app, ["case", str(p), str(tmp_path / "n.json"), "--out", str(tmp_path / "o")])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "o" / "esp32_node_base.step").exists() and (tmp_path / "o" / "esp32_node_lid.stl").exists()


@pytest.mark.skipif(not __import__("pathlib").Path("/Applications/Blender.app").exists(), reason="Blender not installed")
def test_renders_produced(board, tmp_path):
    from hwagent import render
    d, g = board
    p = enclosure.Params()
    res = enclosure.build(g, d)
    enclosure.export(res, tmp_path, "n")
    pcb_file = tmp_path / "n.kicad_pcb"
    pcb.build_pcb(d, pcb_file)
    pngs = render.render(pcb_file, tmp_path / "n_base.stl", tmp_path / "n_lid.stl", g, p.floor + p.standoff, res["overall"],
                         tmp_path / "r", size=(320, 240))
    assert all(f.exists() and f.stat().st_size > 5000 for f in pngs)
