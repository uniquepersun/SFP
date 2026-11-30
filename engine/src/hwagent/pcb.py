import json
import os
import subprocess
import tempfile
from pathlib import Path

from .erc import KICAD_CLI
from .ir import Design

KICAD_PY = "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"  # shortcut: macOS path


def build_pcb(design: Design, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        f.write(design.model_dump_json())
        f.flush()
        r = subprocess.run([KICAD_PY, str(Path(__file__).with_name("pcb_build.py")), f.name, str(path)],
                           capture_output=True, text=True)
    if r.returncode or not path.exists():
        msg = "\n".join(l for l in (r.stderr or r.stdout).splitlines() if "stdpbase" not in l)[-500:]
        raise RuntimeError(f"pcb build failed (exit {r.returncode}): {msg}")
    return path


def run_drc(pcb: Path) -> list[dict]:
    with tempfile.TemporaryDirectory() as d:
        rep = Path(d) / "drc.json"
        r = subprocess.run([KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones", "--save-board", "-o", str(rep), str(pcb)],
                           capture_output=True, text=True)
        if not rep.exists():
            raise RuntimeError(f"kicad-cli drc failed: {r.stderr or r.stdout}")
        j = json.loads(rep.read_text())
    return [{"severity": v["severity"], "type": v["type"], "description": v["description"]}
            for k in ("violations", "unconnected_items", "schematic_parity") for v in j.get(k, [])]


FREEROUTING = Path(os.environ.get("FREEROUTING_JAR", Path.home() / ".cache/hwagent/freerouting-2.6.0.jar"))


def route(pcb: Path, passes: int = 20, timeout: int = 300) -> Path:
    """Autoroute in place: DSN export -> Freerouting -> SES import."""
    if not FREEROUTING.exists():
        raise FileNotFoundError(f"Freerouting jar not found at {FREEROUTING} (set FREEROUTING_JAR)")
    io = str(Path(__file__).with_name("pcb_io.py"))
    dsn, ses = pcb.with_suffix(".dsn"), pcb.with_suffix(".ses")
    for cmd in (
        [KICAD_PY, io, "dsn", str(pcb), str(dsn)],
        ["java", "-jar", str(FREEROUTING), "-de", str(dsn), "-do", str(ses), "-mp", str(passes)],
        [KICAD_PY, io, "ses", str(pcb), str(ses)],
    ):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if r.returncode:
            raise RuntimeError(f"{Path(cmd[0]).name} {cmd[2] if cmd[0] == KICAD_PY else ''} failed: {(r.stderr or r.stdout)[-400:]}")
    return pcb
