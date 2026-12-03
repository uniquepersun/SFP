import json
import os
import subprocess
import tempfile
from pathlib import Path

from . import tools
from .ir import Design


def build_pcb(design: Design, path: Path, area_scale: float = 1.9) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        f.write(json.dumps({**design.model_dump(), "area_scale": area_scale}))  # extra room for dense boards on retry
        f.flush()
        try:
            r = subprocess.run([tools.kicad_python(), str(Path(__file__).with_name("pcb_build.py")), f.name, str(path)],
                               capture_output=True, text=True, timeout=300, env={**os.environ, "HW_FP_LIB": str(tools.kicad_footprints())})
        except subprocess.TimeoutExpired:
            raise RuntimeError("PCB build timed out after 300 s")
    if r.returncode or not path.exists():
        msg = "\n".join(l for l in (r.stderr or r.stdout).splitlines() if "stdpbase" not in l)[-500:]
        raise RuntimeError(f"pcb build failed (exit {r.returncode}): {msg}")
    return path


def run_drc(pcb: Path) -> list[dict]:
    with tempfile.TemporaryDirectory() as d:
        rep = Path(d) / "drc.json"
        try:
            r = subprocess.run([tools.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones", "--save-board", "-o", str(rep), str(pcb)],
                               capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            raise RuntimeError("kicad-cli drc timed out after 300 s")
        if not rep.exists():
            raise RuntimeError(f"kicad-cli drc failed: {r.stderr or r.stdout}")
        j = json.loads(rep.read_text())
    return [{"severity": v["severity"], "type": v["type"], "description": v["description"]}
            for k in ("violations", "unconnected_items", "schematic_parity") for v in j.get(k, [])]


def route(pcb: Path, passes: int = 20, timeout: int = 300, attempts: int = 3) -> Path:
    """Autoroute in place: DSN export -> Freerouting -> SES import. The JVM runs headless and is retried: it crashed
    intermittently on macOS (AWT native crash), which is an infrastructure fault, not a design fault."""
    jar, kpy = tools.freerouting_jar(), tools.kicad_python()  # raise SetupError with the fix if either is missing
    io = str(Path(__file__).with_name("pcb_io.py"))
    dsn, ses = pcb.with_suffix(".dsn"), pcb.with_suffix(".ses")
    java = [tools.java(), "-Djava.awt.headless=true", "-jar", str(jar), "-de", str(dsn), "-do", str(ses), "-mp", str(passes)]

    def sh(cmd, label):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if r.returncode:
            raise RuntimeError(f"{label} failed: {(r.stderr or r.stdout)[-400:]}")

    sh([kpy, io, "dsn", str(pcb), str(dsn)], "dsn export")
    last = None
    for _ in range(attempts):
        ses.unlink(missing_ok=True)
        try:
            sh(java, "freerouting")
            if ses.exists():
                break
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            last = e
    else:
        raise RuntimeError(f"freerouting failed {attempts} times; last error: {str(last)[:300]}")
    sh([kpy, io, "ses", str(pcb), str(ses)], "ses import")
    return pcb
