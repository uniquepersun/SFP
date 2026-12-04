"""Parametric two-part enclosure (CadQuery) fitted to the real board: base tray + lid, board-edge connector cutouts,
plus a solid fit check (board + part bodies vs case). PCB coords: x right, y down. Case coords: y flipped."""
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import cadquery as cq

from .ir import Design
from . import cancel, tools

# Body height above the board surface (mm), by footprint-name prefix. shortcut: estimates, not 3D-model heights;
# replace with STEP model bounding boxes when the model library lands.
HEIGHTS = [("RaspberryPi_Pico", 5.0), ("PinHeader", 8.5), ("ESP32", 3.3), ("USB_C", 3.3), ("SOT-223", 1.8), ("SW_", 2.5),
           ("C_0805", 1.8), ("C_0603", 1.0), ("R_0603", 0.6), ("R_0805", 0.7)]
DEFAULT_H = 2.0


@dataclass
class Params:
    wall: float = 2.0
    floor: float = 2.0
    clearance: float = 0.4  # board-to-wall gap per side
    standoff: float = 3.0  # board underside to floor (through-hole pin tails)
    lip: float = 2.0  # lid lip height
    fit: float = 0.25  # lip-to-wall gap
    ledge: float = 2.5  # how far base ledges reach under the board
    peg: float = 0.7  # lid pegs stay inside the board's 0.8 mm keep-out margin
    corner: float = 2.0  # outer vertical corner radius
    foot_d: float = 7.0  # rubber-foot pocket diameter (4 corners)
    foot_depth: float = 0.6
    label: tuple = (24.0, 10.0, 0.3)  # label recess w, h, depth on the underside
    edge_round: float = 0.8  # outer top/bottom edge radius


def part_height(fp: str) -> float:
    return next((h for p, h in HEIGHTS if fp.startswith(p)), DEFAULT_H)


def read_geometry(pcb: Path) -> dict:
    r = cancel.run([tools.kicad_python(), str(Path(__file__).with_name("pcb_geom.py")), str(pcb)], capture_output=True, text=True, timeout=120)
    line = next((l for l in r.stdout.splitlines() if l.startswith("GEOM")), None)
    if not line:
        raise RuntimeError(f"geometry read failed: {(r.stderr or r.stdout)[-300:]}")
    return json.loads(line[4:])


def box(x0, y0, z0, x1, y1, z1) -> cq.Workplane:
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def rbox(x0, y0, z0, x1, y1, z1, r: float) -> cq.Workplane:
    """Box with rounded vertical corners (outer shell only; cavities stay sharp so the fit check is unchanged)."""
    return box(x0, y0, z0, x1, y1, z1).edges("|Z").fillet(r)


def build(geom: dict, design: Design, p: Params | None = None) -> dict:
    p = p or Params(corner=design.corner_radius_mm)
    ox0, oy0, ox1, oy1 = geom["outline"]
    cx, cy = (ox0 + ox1) / 2, (oy0 + oy1) / 2
    bw, bh, bt = ox1 - ox0, oy1 - oy0, geom["thickness"]
    to_case = lambda x, y: (x - cx, -(y - cy))  # PCB -> case coords
    hx, hy = bw / 2 + p.clearance, bh / 2 + p.clearance  # cavity half extents
    tall = max(part_height(q["fp"]) for q in geom["parts"])
    z_board = p.floor + p.standoff  # board underside
    z_top = z_board + bt
    # only connectors get wall openings; antenna modules stay behind plastic
    edge_of = {c.ref: c.edge for c in design.components if not c.antenna}

    # cutouts for edge-pinned connectors, decided before the split so they sit fully in the base
    conn_h = max([part_height(q["fp"]) for q in geom["parts"] if edge_of.get(q["ref"])] or [0])
    z_split = z_top + conn_h + 1.0
    cuts = []
    for q in geom["parts"]:
        e = edge_of.get(q["ref"])
        if not e:
            continue
        h = part_height(q["fp"])
        (x0, y0), (x1, y1) = to_case(q["x0"], q["y0"]), to_case(q["x1"], q["y1"])
        w_open, h_open = 1.0, 0.8  # opening margin around the connector body
        if e in ("top", "bottom"):
            xc, wd = (x0 + x1) / 2, abs(x1 - x0) + w_open
            if q["fp"] == "RaspberryPi_Pico_Common_SMD":
                wd = 10.0  # clearance around the centred micro-USB receptacle
            y = hy if e == "top" else -hy
            cuts.append(box(xc - wd / 2, y - p.wall - 0.5, z_top - 0.2, xc + wd / 2, y + p.wall + 0.5, z_top + h + h_open))
        else:
            yc, wd = (y0 + y1) / 2, abs(y1 - y0) + w_open
            x = hx if e == "right" else -hx
            cuts.append(box(x - p.wall - 0.5, yc - wd / 2, z_top - 0.2, x + p.wall + 0.5, yc + wd / 2, z_top + h + h_open))

    ow, oh = hx + p.wall, hy + p.wall
    # --- base: tray up to z_split, corner ledges under the board
    base = rbox(-ow, -oh, 0, ow, oh, z_split, p.corner).faces("<Z").edges().fillet(p.edge_round).cut(box(-hx, -hy, p.floor, hx, hy, z_split + 1))
    for sx in (-1, 1):
        for sy in (-1, 1):
            lx = sx * (hx - 0.0)
            base = base.union(box(min(lx, lx - sx * (p.clearance + p.ledge)), min(sy * hy, sy * hy - sy * (p.clearance + p.ledge)),
                                  p.floor, max(lx, lx - sx * (p.clearance + p.ledge)),
                                  max(sy * hy, sy * hy - sy * (p.clearance + p.ledge)), z_board))
    inset = p.foot_d / 2 + p.corner + 1.5  # pockets for adhesive rubber feet, and a recess for a label or QR code
    for sx in (-1, 1):
        for sy in (-1, 1):
            base = base.cut(cq.Workplane("XY").circle(p.foot_d / 2).extrude(p.foot_depth).translate((sx * (ow - inset), sy * (oh - inset), 0)))
    base = base.cut(box(-p.label[0] / 2, -p.label[1] / 2, 0, p.label[0] / 2, p.label[1] / 2, p.label[2]))
    half = p.wall / 2  # step in the inner half of the wall top; the lid lip sits in it, never inside the cavity
    ring = lambda r, z0, z1: box(-hx - r, -hy - r, z0, hx + r, hy + r, z1).cut(box(-hx, -hy, z0 - 1, hx, hy, z1 + 1))
    base = base.cut(ring(half, z_split - p.lip, z_split + 1))
    for c in cuts:
        base = base.cut(c)

    # --- lid: shell from z_split up to the tallest part + 1 mm, with an inner lip and pegs pressing on the board
    z_lid_top = z_top + tall + 1.0 + p.wall
    lid = rbox(-ow, -oh, z_split, ow, oh, z_lid_top, p.corner).faces(">Z").edges().fillet(p.edge_round).cut(box(-hx, -hy, z_split - 1, hx, hy, z_lid_top - p.wall))
    if design.lid_detail == "perimeter_groove":
        # Recess the ring 0.35 mm into the lid, inside the rounded outer edge.
        gx, gy = ow - 3.0, oh - 3.0
        outer = rbox(-gx, -gy, z_lid_top - 0.35, gx, gy, z_lid_top + 1, p.corner)
        inner = rbox(-gx + 0.8, -gy + 0.8, z_lid_top - 1, gx - 0.8, gy - 0.8, z_lid_top + 2, p.corner - 0.8)
        lid = lid.cut(outer.cut(inner))
    lid = lid.union(ring(half - p.fit, z_split - p.lip, z_split))
    for c in cuts:
        lid = lid.cut(c)  # the lip must not block the connector opening
    for q in geom["parts"]:  # key and LED windows so the case shows what the board does
        if q["fp"].startswith(("SW_", "LED_")):
            (x0, y0), (x1, y1) = to_case(q["x0"], q["y0"]), to_case(q["x1"], q["y1"])
            d = max(2.0, min(abs(x1 - x0), abs(y1 - y0)) * (0.62 if q["fp"].startswith("SW_") else 0.7))
            lid = lid.cut(cq.Workplane("XY").circle(d / 2).extrude(p.wall + 2).translate(((x0 + x1) / 2, (y0 + y1) / 2, z_lid_top - p.wall - 0.5)))
    for sx in (-1, 1):
        for sy in (-1, 1):
            px0, py0 = sx * (bw / 2 - p.peg), sy * (bh / 2 - p.peg)  # peg inner corner sits 'peg' inside the board edge
            lid = lid.union(box(min(px0, sx * hx), min(py0, sy * hy), z_top, max(px0, sx * hx), max(py0, sy * hy), z_lid_top - p.wall + 0.5))

    # --- assembly solids for the fit check: board plate + part bodies
    asm = box(-bw / 2, -bh / 2, z_board, bw / 2, bh / 2, z_top)
    for q in geom["parts"]:
        (x0, y0), (x1, y1) = to_case(q["x0"], q["y0"]), to_case(q["x1"], q["y1"])
        asm = asm.union(box(min(x0, x1), min(y0, y1), z_top, max(x0, x1), max(y0, y1), z_top + part_height(q["fp"])))
    clash = lambda a, b: a.intersect(b).val().Volume() if a.intersect(b).vals() else 0.0
    return {"base": base, "lid": lid, "board": asm, "z_split": z_split,
            "overall": (2 * ow, 2 * oh, z_lid_top), "interference": {"base": clash(base, asm), "lid": clash(lid, asm)}}


def export(res: dict, out: Path, name: str) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for k in ("base", "lid"):
        for ext in ("step", "stl"):
            f = out / f"{name}_{k}.{ext}"
            cq.exporters.export(res[k], str(f))
            paths.append(f)
    return paths
