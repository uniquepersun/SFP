import json
import subprocess
import tempfile
from pathlib import Path

KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"  # shortcut: macOS path


def run_erc(sch: Path) -> list[dict]:
    """-> violations [{severity, type, description}], errors and warnings."""
    with tempfile.TemporaryDirectory() as d:
        rep = Path(d) / "erc.json"
        r = subprocess.run([KICAD_CLI, "sch", "erc", "--format", "json", "--severity-all", "-o", str(rep), str(sch)],
                           capture_output=True, text=True)
        if not rep.exists():
            raise RuntimeError(f"kicad-cli erc failed: {r.stderr or r.stdout}")
        j = json.loads(rep.read_text())
    return [{"severity": v["severity"], "type": v["type"], "description": v["description"]}
            for s in j.get("sheets", []) for v in s.get("violations", [])]
