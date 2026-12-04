"""Runs INSIDE KiCad's bundled Python (has pcbnew): python pcb_build.py design.json out.kicad_pcb
Builds a board from the IR: footprints from KiCad libs, nets on pads, connectivity-aware placement,
edge-pinned connectors, antenna keepout, GND pour on the bottom layer."""
import json
import math
import os
import random
import sys

import pcbnew

FP_LIB = os.environ.get("HW_FP_LIB", "")  # set by pcb.py from the detected KiCad install
MM = pcbnew.FromMM
MIN_DRILL, PAD_GAP, EDGE_GAP, ORIGIN, MIN_TRACK = 0.3, 0.6, 0.8, 30.0, 0.15  # mm
LOW_WEIGHT = {"GND": 0.05}  # nets that a pour handles


def mm(v) -> float:
    return pcbnew.ToMM(v)


class Part:
    def __init__(self, comp: dict, fp):
        self.c, self.fp = comp, fp
        self.w = self.h = 0.0
        self.pads: dict[str, tuple[float, float]] = {}  # net -> list handled in nets map
        self.pad_off: list[tuple[str, float, float]] = []  # (net, dx, dy) from bbox centre
        self.x = self.y = 0.0
        self.measure()

    def measure(self):
        bb = self.fp.GetBoundingBox(False)
        cx, cy = bb.GetCenter().x, bb.GetCenter().y
        self.w, self.h = mm(bb.GetWidth()), mm(bb.GetHeight())
        self.origin_off = (mm(self.fp.GetPosition().x - cx), mm(self.fp.GetPosition().y - cy))
        self.pad_off = [(self.c["pins"][p.GetNumber()], mm(p.GetPosition().x - cx), mm(p.GetPosition().y - cy))
                        for p in self.fp.Pads() if p.GetNumber() in self.c["pins"]]
        self.all_pads = [(mm(p.GetPosition().x - cx), mm(p.GetPosition().y - cy), mm(p.GetSizeX()), mm(p.GetSizeY()))
                         for p in self.fp.Pads()]


def overlap(a: Part, b: Part) -> float:
    dx = (a.w + b.w) / 2 + PAD_GAP - abs(a.x - b.x)
    dy = (a.h + b.h) / 2 + PAD_GAP - abs(a.y - b.y)
    return dx * dy if dx > 0 and dy > 0 else 0.0


def cost(parts: list[Part], nets: dict[str, list[tuple[Part, float, float]]], W: float, H: float) -> float:
    total = 0.0
    for n, pins in nets.items():
        xs = [p.x + dx for p, dx, _ in pins]
        ys = [p.y + dy for p, _, dy in pins]
        total += LOW_WEIGHT.get(n, 1.0) * ((max(xs) - min(xs)) + (max(ys) - min(ys)))
    for i, a in enumerate(parts):
        for b in parts[i + 1:]:
            total += 400 * overlap(a, b)
    return total


def snap_edge(p: Part, W: float, H: float) -> None:
    """Keep the part on the board; edge-pinned parts go flush on their pinned axis."""
    p.x = min(max(p.x, p.w / 2 + EDGE_GAP), W - p.w / 2 - EDGE_GAP)
    p.y = min(max(p.y, p.h / 2 + EDGE_GAP), H - p.h / 2 - EDGE_GAP)
    e = p.c["edge"]
    if e == "top":
        p.y = p.h / 2
    elif e == "bottom":
        p.y = H - p.h / 2
    elif e == "left":
        p.x = p.w / 2
    elif e == "right":
        p.x = W - p.w / 2


def place(parts: list[Part], W: float, H: float, rng: random.Random, iters: int = 30000) -> float:
    nets: dict[str, list] = {}
    for p in parts:
        p.fixed_edge = bool(p.c["edge"])
        for n, dx, dy in p.pad_off:
            nets.setdefault(n, []).append((p, dx, dy))
        p.x, p.y = rng.uniform(p.w / 2, W - p.w / 2), rng.uniform(p.h / 2, H - p.h / 2)
        snap_edge(p, W, H)
    cur = cost(parts, nets, W, H)
    T = max(W, H) / 2
    for i in range(iters):
        t = T * (1 - i / iters) + 0.05
        p = rng.choice(parts)
        ox, oy = p.x, p.y
        p.x += rng.gauss(0, t)
        p.y += rng.gauss(0, t)
        snap_edge(p, W, H)
        new = cost(parts, nets, W, H)  # shortcut: full recompute is O(n^2); fine for tens of parts
        if new <= cur or rng.random() < math.exp((cur - new) / max(t * 2, 1e-6)):
            cur = new
        else:
            p.x, p.y = ox, oy
    return cur


def build(design: dict, out: str) -> None:
    board = pcbnew.CreateEmptyBoard()
    board.GetDesignSettings().m_TrackMinWidth = MM(MIN_TRACK)  # the router draws 0.15 mm tracks; JLC's minimum is 0.127
    nets = {}
    for n in sorted({n for c in design["components"] for n in c["pins"].values()}):
        item = pcbnew.NETINFO_ITEM(board, n)
        board.Add(item)
        nets[n] = item
    parts = []
    for c in design["components"]:
        if not c["footprint"]:
            raise ValueError(f"{c['ref']} has no footprint")
        lib, name = c["footprint"].split(":")
        if not FP_LIB:
            raise ValueError("HW_FP_LIB is not set: run through hwagent.pcb.build_pcb")
        fp = pcbnew.FootprintLoad(os.path.join(FP_LIB, lib + ".pretty"), name)
        if fp is None:
            raise ValueError(f"footprint {c['footprint']} not found")
        fp.SetReference(c["ref"])
        fp.SetValue(c["value"] or name)
        if c["rotation"]:
            fp.SetOrientationDegrees(c["rotation"])
        for pad in fp.Pads():
            d = pad.GetDrillSize()
            if 0 < d.x < MM(MIN_DRILL):  # shortcut: JLC standard min drill; make it a fab-profile setting
                pad.SetDrillSize(pcbnew.VECTOR2I(MM(MIN_DRILL), MM(MIN_DRILL)))
            n = c["pins"].get(pad.GetNumber())
            if n:
                pad.SetNet(nets[n])
        parts.append(Part(c, fp))

    area = sum((p.w + PAD_GAP) * (p.h + PAD_GAP) for p in parts)
    W = H = 0.0
    scale, rng = design.get("area_scale", 1.9), random.Random(1)
    for _ in range(8):  # grow the board until placement is overlap-free
        W = math.sqrt(area * scale * design.get("aspect_ratio", 1.15))
        H = area * scale / W
        W = max(W, max(p.w for p in parts) + 12.0)  # routing lanes beside the widest part (the module)
        H = max(H, max(p.h for p in parts) + 4.0)
        place(parts, W, H, rng)
        if all(overlap(a, b) == 0 for i, a in enumerate(parts) for b in parts[i + 1:]):
            break
        scale *= 1.15
    else:
        raise RuntimeError("could not place parts without overlap")

    for p in parts:
        pos = pcbnew.VECTOR2I(MM(ORIGIN + p.x + p.origin_off[0]), MM(ORIGIN + p.y + p.origin_off[1]))
        p.fp.SetPosition(pos)
        board.Add(p.fp)
        if p.c["antenna"]:
            antenna_keepout(board, p, W, H)

    x0, y0, x1, y1 = (MM(ORIGIN), MM(ORIGIN), MM(ORIGIN + W), MM(ORIGIN + H))
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetStart(pcbnew.VECTOR2I(int(a[0]), int(a[1])))
        s.SetEnd(pcbnew.VECTOR2I(int(b[0]), int(b[1])))
        s.SetWidth(MM(0.1))
        board.Add(s)
    gnd = design.get("ground_net", "GND")
    if gnd in nets:
        z = pcbnew.ZONE(board)
        z.SetLayer(pcbnew.B_Cu)
        z.SetNet(nets[gnd])
        z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)  # solid pad connections: thin thermal spokes starve on small pads
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)  # no orphaned copper islands
        o = z.Outline()
        o.NewOutline()
        for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            o.Append(int(px), int(py))
        board.Add(z)  # filled later by kicad-cli (pcbnew's ZONE_FILLER segfaults headless)
    board.Save(out)


def antenna_keepout(board, p: Part, W: float, H: float) -> None:
    """Rule area over the pad-free end of the module (the end facing the board edge it is pinned to)."""
    e = p.c["edge"] or "top"
    pads = p.all_pads
    top, bot = min(py - sy / 2 for _, py, _, sy in pads), max(py + sy / 2 for _, py, _, sy in pads)
    left, right = min(px - sx / 2 for px, _, sx, _ in pads), max(px + sx / 2 for px, _, sx, _ in pads)
    x0, y0, x1, y1 = p.x - p.w / 2, p.y - p.h / 2, p.x + p.w / 2, p.y + p.h / 2
    # edge-facing side of the module, up to its first pad
    box = {"top": (x0, y0, x1, p.y + top - 0.3), "bottom": (x0, p.y + bot + 0.3, x1, y1),
           "left": (x0, y0, p.x + left - 0.3, y1), "right": (p.x + right + 0.3, y0, x1, y1)}[e]
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    ls = pcbnew.LSET()
    ls.AddLayer(pcbnew.F_Cu)
    ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    o = z.Outline()
    o.NewOutline()
    for px, py in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])):
        o.Append(MM(ORIGIN + px), MM(ORIGIN + py))
    board.Add(z)


if __name__ == "__main__":
    build(json.load(open(sys.argv[1])), sys.argv[2])
