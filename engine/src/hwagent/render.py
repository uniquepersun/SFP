import json
import subprocess
import tempfile
from pathlib import Path

from .erc import KICAD_CLI

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"  # shortcut: macOS path


def render(pcb: Path, base_stl: Path, lid_stl: Path, geom: dict, z_board: float, overall, out: Path,
           flip_y: bool = False, size: tuple[int, int] = (1600, 1200), samples: int = 96, look: str = "graphite") -> list[Path]:
    """Hero, exploded and USB-face renders of board + case. geom = enclosure.read_geometry(pcb)."""
    out.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = geom["outline"]
    glb = out / "board.glb"
    r = subprocess.run([KICAD_CLI, "pcb", "export", "glb", "--force", "--include-tracks", "--include-pads", "--include-zones",
                        "--include-silkscreen", "--include-soldermask", "--subst-models",
                        "--user-origin", f"{(x0 + x1) / 2}x{(y0 + y1) / 2}mm", "-o", str(glb), str(pcb)],
                       capture_output=True, text=True)
    if not glb.exists():
        raise RuntimeError(f"glb export failed: {(r.stderr or r.stdout)[-300:]}")
    params = {"glb": str(glb), "base": str(base_stl), "lid": str(lid_stl), "z_board": z_board, "overall": list(overall),
              "out": str(out), "flip_y": flip_y, "w": size[0], "h": size[1], "samples": samples, "look": look}
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(params, f)
        f.flush()
        b = subprocess.run([BLENDER, "-b", "-P", str(Path(__file__).with_name("render_blender.py")), "--", f.name],
                           capture_output=True, text=True, timeout=600)
    pngs = [out / f"{n}.png" for n in ("hero", "exploded", "front_usb")]
    if not all(p.exists() for p in pngs):
        raise RuntimeError(f"blender render failed: {(b.stderr or b.stdout)[-600:]}")
    return pngs
