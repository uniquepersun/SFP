from pathlib import Path

from hwagent import render as R


def test_default_gallery_covers_the_requested_families():
    g = R.default_gallery()
    fams = {k.split("_")[0] for k in g}
    assert fams == {"glass", "frosted", "aluminium", "plastic"}
    assert all(sum(k.startswith(f) for k in g) >= 3 for f in fams)  # several colour options per family
    assert len(R.GALLERY_VIEWS) == 10
    for need in ("corner_fr", "corner_fl", "corner_br", "corner_bl", "front", "back", "left", "right", "top", "bottom"):
        assert need in R.GALLERY_VIEWS and need in R.VIEWS


def test_bottom_view_looks_up_without_a_floor():
    v = R.VIEWS["bottom"]
    assert v["el"] < 0 and v["floor"] is False and v["ortho"]


def test_index_lists_every_image(tmp_path):
    idx = R.write_index(tmp_path, ["glass_clear", "plastic_red"], ["front", "top"])
    html = idx.read_text()
    assert html.count("<img") == 4 and "glass_clear/front.png" in html and "plastic red" in html
