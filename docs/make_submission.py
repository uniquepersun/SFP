"""Build a size-checked submission ZIP with the verified Pico run and a secret scan."""
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
sample = DOCS / "sample_outputs"
team = json.loads((DOCS / "team.json").read_text())
name = sys.argv[1] if len(sys.argv) > 1 else team["team_name"]
if not re.fullmatch(r"[\w -]+", name):
    sys.exit("Use a team name containing letters, numbers, spaces or hyphens.")
name = name.replace(" ", "_")
design = json.loads((sample / "architecture.json").read_text())["name"]
for rel in ("prompt.txt", "architecture.json", "report.md", f"{design}.kicad_sch", f"{design}.kicad_pcb",
            f"view/{design}.svg", "view/pcb_top.png", "renders/index.html"):
    if not (sample / rel).is_file():
        sys.exit(f"Missing sample output: {rel}")
if not list(sample.glob("renders/*/*.png")):
    sys.exit("Missing sample render")
tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
files = {f"source/{f}": ROOT / f for f in tracked if f and f != "HANDOFF.md" and not
         (f.startswith("docs/sample_outputs/") or f in {"docs/demo_pico.mp4", "docs/report.pdf", "docs/report.html"})}
files.update({f"sample_outputs/{p.relative_to(sample)}": p for p in sample.rglob("*") if p.is_file()})
ev = ROOT / "engine/eval"
files.update({f"evaluation/{p.relative_to(ev)}": p for p in ev.rglob("*")
              if p.is_file() and p.suffix in {".json", ".md", ".log"} and not any(s.endswith("_builds") for s in p.parts)})
files.update({"Project_Report.pdf": DOCS / "report.pdf", "Demo_Video.mp4": DOCS / "demo_pico.mp4"})
secret = re.compile(rb"(sk-[A-Za-z0-9]{16,}|gsk_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_\-]{20,}|nvapi-[A-Za-z0-9_\-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY)")
with tempfile.TemporaryDirectory(dir=ROOT) as temp:
    archive = Path(temp) / f"{name}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dest, path in sorted(files.items()):
            data = path.read_bytes()
            if path.name.startswith(".env") and path.name != ".env.example":
                sys.exit(f"Excluded configuration required: {dest}")
            for hit in secret.finditer(data):
                if not any(k in hit[0].lower() for k in (b"fake", b"leak", b"secret", b"abcdefgh", b"example", b"aaaaaaaa")):
                    sys.exit(f"Possible secret in {dest}")
            z.writestr(f"{name}/{dest}", data)
        z.writestr(f"{name}/SUBMISSION.md", f"""# SFP

Watch the narrated Pico build walkthrough in Demo_Video.mp4. Project_Report.pdf describes the agent's controller choice, generated hardware, and engineering checks.

Open sample_outputs/prompt.txt for the original brief and sample_outputs/architecture.json for the model decision. The same folder contains the editable KiCad schematic and routed PCB, enclosure STLs, and the engineering report. Open sample_outputs/renders/index.html to view the finish chosen by the model.

The implementation and setup instructions are in source/README.md. The earlier ESP32 evaluation and its recorded results are in evaluation/.

Repository: {team['repo_link']}
""")
    with zipfile.ZipFile(archive) as z:
        if z.testzip():
            sys.exit("ZIP integrity check failed")
    size = archive.stat().st_size
    if size >= 10 * 1024 * 1024:
        sys.exit(f"Submission exceeds 10 MiB ({size} bytes)")
    archive.replace(ROOT / archive.name)
print(f"{name}.zip · {size:,} bytes · integrity and secret checks passed")
