"""Viewable files made from a finished stage: schematic SVG, PCB image, 3D board model. Never fatal: a missing viewer file is just absent."""
import subprocess
from pathlib import Path

from . import cancel, tools


def _cli(args: list, timeout: int = 120) -> bool:
    try:
        return cancel.run([tools.kicad_cli(), *args], capture_output=True, timeout=timeout).returncode == 0
    except cancel.Cancelled:
        raise
    except Exception:
        return False


def schematic_svg(sch: Path, out: Path) -> Path | None:
    d = out / "view"
    d.mkdir(parents=True, exist_ok=True)
    _cli(["sch", "export", "svg", "--exclude-drawing-sheet", "-o", str(d), str(sch)])
    svg = d / f"{sch.stem}.svg"
    return svg if svg.exists() else None


def pcb_png(pcb: Path, out: Path) -> Path | None:
    d = out / "view"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "pcb_top.png"
    _cli(["pcb", "render", "--side", "top", "--width", "1600", "--height", "1000", "--quality", "basic", "--background", "opaque", "-o", str(f), str(pcb)])
    return f if f.exists() else None


def board_glb(pcb: Path, out: Path) -> Path | None:
    d = out / "view"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "board.glb"
    _cli(["pcb", "export", "glb", "--force", "--include-tracks", "--include-pads", "--include-zones", "--include-silkscreen", "--include-soldermask",
          "--subst-models", "-o", str(f), str(pcb)], 180)
    return f if f.exists() else None
