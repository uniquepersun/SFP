"""Runs INSIDE KiCad's Python: python pcb_io.py dsn|ses <pcb> <file>  (Specctra export / session import)."""
import sys

import pcbnew

mode, pcb, f = sys.argv[1:4]
board = pcbnew.LoadBoard(pcb)
if mode == "dsn":
    for z in [z for z in board.Zones() if not z.GetIsRuleArea()]:
        board.Remove(z)  # in-memory only: route both layers, the GND pour is added back by the saved board
    ok = pcbnew.ExportSpecctraDSN(board, f)
else:
    ok = pcbnew.ImportSpecctraSES(board, f)
    board.Save(pcb)
sys.exit(0 if ok else 1)
