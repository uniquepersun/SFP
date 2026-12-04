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
video_extensions = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv"}
files = {f: ROOT / f for f in tracked if f and f not in {"README.md", "HANDOFF.md"}
         and Path(f).suffix.lower() not in video_extensions}
submission = (DOCS / "SUBMISSION.md").read_text().replace("](./", "](docs/").replace("](../", "](")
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
            info = zipfile.ZipInfo.from_file(path, f"{name}/{dest}")
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        z.writestr(f"{name}/README.md", submission)
    with zipfile.ZipFile(archive) as z:
        if z.testzip():
            sys.exit("ZIP integrity check failed")
    size = archive.stat().st_size
    if size >= 10_000_000:
        sys.exit(f"Submission exceeds 10 MB ({size} bytes)")
    archive.replace(ROOT / archive.name)
print(f"{name}.zip · {size:,} bytes · integrity and secret checks passed")
