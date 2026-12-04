import json
import subprocess
import tempfile
from pathlib import Path

from . import cancel, tools


def run_erc(sch: Path, timeout: int = 180) -> list[dict]:
    """-> violations [{severity, type, description}], errors and warnings."""
    with tempfile.TemporaryDirectory() as d:
        rep = Path(d) / "erc.json"
        try:
            r = cancel.run([tools.kicad_cli(), "sch", "erc", "--format", "json", "--severity-all", "-o", str(rep), str(sch)],
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"kicad-cli erc timed out after {timeout}s")
        if not rep.exists():
            raise RuntimeError(f"kicad-cli erc failed: {r.stderr or r.stdout}")
        j = json.loads(rep.read_text())
    return [{"severity": v["severity"], "type": v["type"], "description": v["description"]}
            for s in j.get("sheets", []) for v in s.get("violations", [])]
