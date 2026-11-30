"""Runs INSIDE KiCad's bundled Python (has pcbnew): python pcb_build.py design.json out.kicad_pcb
Builds a board from the IR: footprints from KiCad libs, nets on pads, shelf placement, outline."""
import json
import os
import sys

import pcbnew

FP_LIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
MM = pcbnew.FromMM
GAP, MARGIN, ROW_W, MIN_DRILL = 2.0, 3.0, 40.0, 0.3  # mm


def build(design: dict, out: str) -> None:
    board = pcbnew.CreateEmptyBoard()
    nets = {}
    for n in sorted({n for c in design["components"] for n in c["pins"].values()}):
        item = pcbnew.NETINFO_ITEM(board, n)
        board.Add(item)
        nets[n] = item
    x = y = row_h = 0.0
    for c in design["components"]:
        if not c["footprint"]:
            raise ValueError(f"{c['ref']} has no footprint")
        lib, name = c["footprint"].split(":")
        fp = pcbnew.FootprintLoad(os.path.join(FP_LIB, lib + ".pretty"), name)
        if fp is None:
            raise ValueError(f"footprint {c['footprint']} not found")
        fp.SetReference(c["ref"])
        fp.SetValue(c["value"] or name)
        for pad in fp.Pads():
            d = pad.GetDrillSize()
            if 0 < d.x < MM(MIN_DRILL):  # shortcut: JLC standard min drill; make it a fab-profile setting
                pad.SetDrillSize(pcbnew.VECTOR2I(MM(MIN_DRILL), MM(MIN_DRILL)))
            n = c["pins"].get(pad.GetNumber())
            if n:
                pad.SetNet(nets[n])
        bb = fp.GetBoundingBox(False)
        w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
        if x and x + w > ROW_W:
            x, y, row_h = 0.0, y + row_h + GAP, 0.0
        # place so the bbox top-left lands at (x, y)
        fp.SetPosition(pcbnew.VECTOR2I(MM(MARGIN + x) + (fp.GetPosition().x - bb.GetX()),
                                       MM(MARGIN + y) + (fp.GetPosition().y - bb.GetY())))
        board.Add(fp)
        x, row_h = x + w + GAP, max(row_h, h)
    bb = pcbnew.BOX2I()
    for f in board.GetFootprints():
        bb.Merge(f.GetBoundingBox(False))  # bodies only; board bbox would include stray text
    x0, y0 = bb.GetX() - MM(MARGIN), bb.GetY() - MM(MARGIN)
    x1, y1 = bb.GetRight() + MM(MARGIN), bb.GetBottom() + MM(MARGIN)
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetStart(pcbnew.VECTOR2I(int(a[0]), int(a[1])))
        s.SetEnd(pcbnew.VECTOR2I(int(b[0]), int(b[1])))
        s.SetWidth(MM(0.1))
        board.Add(s)
    board.Save(out)


if __name__ == "__main__":
    build(json.load(open(sys.argv[1])), sys.argv[2])
