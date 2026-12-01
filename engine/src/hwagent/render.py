"""Render presets (views, lighting, finish, background) and the KiCad GLB -> Blender pipeline."""
import json
import subprocess
import tempfile
from pathlib import Path

from .erc import KICAD_CLI

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"  # shortcut: macOS path

# az: degrees around the product from the front (+ = towards its right); el: degrees above the floor
VIEWS = {
    "hero": dict(az=35, el=25, fstop=9),
    "iso": dict(az=45, el=35, fstop=11),
    "front": dict(az=0, el=6, fstop=11),
    "back": dict(az=180, el=6, fstop=11),
    "left": dict(az=-90, el=6, fstop=11),
    "right": dict(az=90, el=6, fstop=11),
    "top": dict(az=0, el=89, ortho=True),
    "top_open": dict(az=0, el=89, ortho=True, lid="off"),  # lid removed: board layout from above
    "low": dict(az=30, el=8, fstop=7, zoom=1.15),
    "exploded": dict(az=32, el=22, lift=1.15, fstop=14),
    "open": dict(az=28, el=40, lid="off", fstop=11),
    "closeup": dict(),  # resolved per edge connector, see _closeups
}
LIGHTS = {
    "studio": dict(world=((0.035, 0.04, 0.05), (0.55, 0.60, 0.68), 0.7), lights=[
        dict(pos=(0.9, -0.8, 4.2), target_z=0.4, energy=90000, size=(1.4, 1.0), color=(1.0, 0.96, 0.9)),
        dict(pos=(-1.4, -0.5, 2.0), target_z=0.4, energy=14000, size=(1.2, 0.9), color=(0.85, 0.9, 1.0)),
        dict(pos=(-0.3, 1.5, 2.6), target_z=0.5, energy=60000, size=(1.5, 0.5), color=(0.7, 0.85, 1.0))]),
    "daylight": dict(world=((0.5, 0.55, 0.62), (0.85, 0.9, 0.98), 1.0), lights=[
        dict(pos=(0.0, -0.3, 5.0), target_z=0.3, energy=140000, size=(2.2, 2.2), color=(1.0, 0.98, 0.94)),
        dict(pos=(-1.2, -0.8, 2.0), target_z=0.4, energy=25000, size=(1.4, 1.0), color=(0.9, 0.95, 1.0))]),
    "dramatic": dict(world=((0.004, 0.004, 0.006), (0.03, 0.035, 0.05), 0.5), lights=[
        dict(pos=(1.3, 1.0, 1.6), target_z=0.4, energy=160000, size=(0.5, 1.4), color=(0.75, 0.88, 1.0)),
        dict(pos=(-1.0, -1.0, 1.0), target_z=0.3, energy=9000, size=(0.8, 0.6), color=(1.0, 0.7, 0.45))]),
    "catalog": dict(world=((0.8, 0.8, 0.82), (0.95, 0.95, 0.97), 1.0), lights=[
        dict(pos=(0.8, -1.0, 3.5), target_z=0.4, energy=80000, size=(2.0, 2.0), color=(1, 1, 1)),
        dict(pos=(-1.2, -0.7, 2.5), target_z=0.4, energy=50000, size=(2.0, 2.0), color=(1, 1, 1)),
        dict(pos=(0.0, 1.4, 2.5), target_z=0.4, energy=40000, size=(2.0, 1.0), color=(1, 1, 1))]),
}
FINISHES = {  # base kind/colour, lid kind/colour (linear rgb)
    "graphite_smoked": ("satin", (0.045, 0.05, 0.06), "smoked", (0.35, 0.40, 0.45)),
    "white_clear": ("satin", (0.75, 0.75, 0.73), "clear", (1.0, 1.0, 1.0)),
    "black_matte": ("matte", (0.02, 0.02, 0.022), "matte", (0.02, 0.02, 0.022)),
    "aluminum": ("metal", (0.8, 0.8, 0.82), "metal", (0.8, 0.8, 0.82)),
    "glossy_color": ("glossy", None, "glossy", None),  # needs color
    "matte_color": ("matte", None, "matte", None),  # needs color
}
BACKGROUNDS = ("dark", "white", "transparent")
QUALITY = {"draft": (24, (800, 600)), "final": (96, (1600, 1200))}


def hex_to_linear(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(round((int(h[i:i + 2], 16) / 255) ** 2.2, 4) for i in (0, 2, 4))


def finish_spec(finish: str, color: str | None) -> dict:
    if finish not in FINISHES:
        raise ValueError(f"unknown finish {finish!r}; choose from {sorted(FINISHES)}")
    bk, bc, lk, lc = FINISHES[finish]
    if bc is None:
        if not color:
            raise ValueError(f"finish {finish!r} needs a color, e.g. --color '#c0392b'")
        bc = lc = hex_to_linear(color)
    elif color and finish != "aluminum":  # a colour on a preset recolours the base, the lid keeps its look
        bc = hex_to_linear(color)
    return {"base_kind": bk, "base_rgb": list(bc), "lid_kind": lk, "lid_rgb": list(lc)}


def _closeups(geom: dict, design, overall) -> list[dict]:
    """One close-up per edge-pinned connector, aimed at it from outside the wall it opens through."""
    from . import enclosure as E
    if design is None:
        return []
    x0, y0, x1, y1 = geom["outline"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    z_top = E.Params().floor + E.Params().standoff + geom["thickness"]
    az = {"bottom": 0, "top": 180, "left": -90, "right": 90}
    out = []
    for c in design.components:
        if not c.edge or c.antenna:
            continue
        q = next(p for p in geom["parts"] if p["ref"] == c.ref)
        out.append(dict(name=f"closeup_{c.ref}", az=az[c.edge], el=12, zoom=1.25, fstop=5.6,
                        focus=[(q["x0"] + q["x1"]) / 2 - cx, -((q["y0"] + q["y1"]) / 2 - cy), z_top + E.part_height(q["fp"]) / 2]))
    return out


def resolve_views(names, geom, design, overall) -> list[dict]:
    views, closeups = [], None
    for n in names:
        if n == "closeup":
            closeups = closeups if closeups is not None else _closeups(geom, design, overall)
            views += closeups
        elif n in VIEWS:
            views.append({"name": n, **VIEWS[n]})
        else:
            raise ValueError(f"unknown view {n!r}; choose from {sorted(VIEWS)}")
    return views


def render(pcb: Path, base_stl: Path, lid_stl: Path, geom: dict, z_board: float, overall, out: Path,
           views=("hero", "exploded", "top"), light: str = "studio", finish: str = "graphite_smoked",
           color: str | None = None, bg: str = "dark", quality: str = "final", design=None,
           size: tuple[int, int] | None = None, samples: int | None = None) -> list[Path]:
    """Render the chosen views. Returns the PNG paths."""
    if light not in LIGHTS:
        raise ValueError(f"unknown light {light!r}; choose from {sorted(LIGHTS)}")
    if bg not in BACKGROUNDS:
        raise ValueError(f"unknown background {bg!r}; choose from {BACKGROUNDS}")
    if quality not in QUALITY:
        raise ValueError(f"unknown quality {quality!r}; choose from {sorted(QUALITY)}")
    spp, default_size = QUALITY[quality]
    vs = resolve_views(views, geom, design, overall)
    out.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = geom["outline"]
    glb = out / "board.glb"
    r = subprocess.run([KICAD_CLI, "pcb", "export", "glb", "--force", "--include-tracks", "--include-pads", "--include-zones",
                        "--include-silkscreen", "--include-soldermask", "--subst-models",
                        "--user-origin", f"{(x0 + x1) / 2}x{(y0 + y1) / 2}mm", "-o", str(glb), str(pcb)],
                       capture_output=True, text=True)
    if not glb.exists():
        raise RuntimeError(f"glb export failed: {(r.stderr or r.stdout)[-300:]}")
    w, h = size or default_size
    params = {"glb": str(glb), "base": str(base_stl), "lid": str(lid_stl), "z_board": z_board, "overall": list(overall),
              "out": str(out), "w": w, "h": h, "samples": samples or spp, "views": vs, "light": LIGHTS[light],
              "finish": finish_spec(finish, color), "bg": bg}
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(params, f)
        f.flush()
        b = subprocess.run([BLENDER, "-b", "-P", str(Path(__file__).with_name("render_blender.py")), "--", f.name],
                           capture_output=True, text=True, timeout=1800)
    pngs = [out / f"{v['name']}.png" for v in vs]
    missing = [p.name for p in pngs if not p.exists()]
    if missing:
        raise RuntimeError(f"blender did not produce {missing}: {(b.stderr or b.stdout)[-600:]}")
    return pngs
