"""Runs INSIDE KiCad's Python: python pcb_geom.py board.kicad_pcb  -> JSON on stdout.
Board outline and per-footprint bodies in mm (KiCad coords: y grows downward)."""
import json
import sys

import pcbnew

mm = pcbnew.ToMM
b = pcbnew.LoadBoard(sys.argv[1])
e = b.GetBoardEdgesBoundingBox()
parts = []
for f in b.GetFootprints():
    bb = f.GetBoundingBox(False)
    parts.append({"ref": f.GetReference(), "fp": str(f.GetFPID().GetLibItemName()), "lib": str(f.GetFPID().GetLibNickname()),
                  "x0": mm(bb.GetX()), "y0": mm(bb.GetY()), "x1": mm(bb.GetRight()), "y1": mm(bb.GetBottom())})
print("GEOM" + json.dumps({"outline": [mm(e.GetX()), mm(e.GetY()), mm(e.GetRight()), mm(e.GetBottom())], "parts": parts,
                           "thickness": mm(b.GetDesignSettings().GetBoardThickness())}))
