import pytest

from hwagent import enclosure, erc, pcb
from hwagent.blocks import esp32_sensor_node

pytestmark = pytest.mark.skipif(not erc.Path(erc.KICAD_CLI).exists(), reason="KiCad not installed")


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


def test_usb_opening_is_cut(board):
    d, g = board
    with_cut = enclosure.build(g, d)["base"].val().Volume()
    d.components[0].edge = ""  # J1 no longer edge-pinned: no opening
    assert enclosure.build(g, d)["base"].val().Volume() > with_cut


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
