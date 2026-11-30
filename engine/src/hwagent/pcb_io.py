"""Runs INSIDE KiCad's Python: python pcb_io.py dsn|ses <pcb> <file>  (Specctra export / session import)."""
import sys

import pcbnew

mode, pcb, f = sys.argv[1:4]
board = pcbnew.LoadBoard(pcb)
if mode == "dsn":
    ok = pcbnew.ExportSpecctraDSN(board, f)
else:
    ok = pcbnew.ImportSpecctraSES(board, f)
    board.Save(pcb)
sys.exit(0 if ok else 1)
