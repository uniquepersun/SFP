"""Builds the submission zip (< 10 MB) with a secret scan. Usage: python3 docs/make_submission.py TeamName
Contents: report.pdf, demo_video.mp4, source/ (tracked files only), sample_outputs/ (one real run, downscaled), evaluation/, SUBMISSION.md"""
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import json
_t = json.loads((Path(__file__).parent / "team.json").read_text()) if (Path(__file__).parent / "team.json").exists() else {}
TEAM = sys.argv[1] if len(sys.argv) > 1 else (_t.get("team_name") or "SFP").replace(" ", "_")
LIMIT = 10 * 1024 * 1024
RUN = Path("/tmp/vid/final_run")  # a real `hw design` run, see the demo script
FAKE_MARKERS = ("fake", "leak", "secret", "abcdefgh", "example")  # words that mark a test value, never a real key
SECRET = re.compile(rb"(sk-[A-Za-z0-9]{16,}|gsk_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_\-]{20,}|nvapi-[A-Za-z0-9_\-]{16,}|sk-or-[A-Za-z0-9\-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY)")

stage = Path("/tmp/submission_stage") / TEAM
shutil.rmtree(stage.parent, ignore_errors=True)
stage.mkdir(parents=True)

# source: tracked files only (so .env, build outputs and caches can never be included)
files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
for f in files:
    if f == "HANDOFF.md":  # internal notes for the next engineer, not part of the submission
        continue
    if f.startswith(("engine/eval/results_v1/",)) and f.endswith("_builds"):
        continue
    dst = stage / "source" / f
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / f, dst)

shutil.copy2(ROOT / "docs" / "report.pdf", stage / "Project_Report.pdf")
vid = ROOT / "docs" / "demo.mp4"
if vid.exists():
    shutil.copy2(vid, stage / "Demo_Video.mp4")

ev = stage / "evaluation"
ev.mkdir()
for p in (ROOT / "engine" / "eval").rglob("*"):
    if p.is_file() and p.suffix in (".json", ".md", ".log") and not any(part.endswith("_builds") for part in p.parts):
        d = ev / p.relative_to(ROOT / "engine" / "eval")
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, d)

if RUN.exists():  # a real end-to-end run: report, design files and a few downscaled renders
    so = stage / "sample_outputs"
    so.mkdir()
    for name in ("report.md", "architecture.json"):
        if (RUN / name).exists():
            shutil.copy2(RUN / name, so / name)
    for p in RUN.glob("*.design.json"):
        shutil.copy2(p, so / p.name)
    from PIL import Image
    for rel in ("glass_clear/corner_fr", "frosted_white/corner_fr", "aluminium_natural/corner_fr", "plastic_red/corner_fr", "plastic_blue/top", "aluminium_black/bottom"):
        src = RUN / "renders" / f"{rel}.png"
        if src.exists():
            im = Image.open(src).convert("RGB")
            im.thumbnail((640, 480))
            im.save(so / (rel.replace("/", "_") + ".jpg"), quality=80)

(stage / "SUBMISSION.md").write_text(f"""# {TEAM}: SFP

| Required item | Where |
|---|---|
| 1. Demo video (end-to-end workflow) | `Demo_Video.mp4` (synthetic voice-over; script in `source/docs/VOICEOVER.md`) |
| 2. Source code, configuration, supporting files | `source/` (tracked files only; `.env.example` shows configuration; no secrets) |
| Exports of tools/workflows | No n8n or similar: the workflow is the `hw design` pipeline (`source/engine/src/hwagent/pipeline.py`) and `source/docs/architecture.svg` |
| Dependencies and documentation | `source/README.md`, `source/engine/pyproject.toml` + `uv.lock` |
| 3. Project report (2-3 pages) | `Project_Report.pdf` |
| Evaluation data | `evaluation/` (test set, result JSON/markdown, before/after fixes, JVM crash log) |
| Sample outputs from a real run | `sample_outputs/` |

GitHub repository: {_t.get('repo_link') or 'REPO_LINK'}

Run it: see `source/README.md` (macOS with KiCad, Blender, Java and uv; `uv run hw doctor` checks the setup).
""")

zpath = ROOT / f"{TEAM}.zip"
zpath.unlink(missing_ok=True)
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            z.write(p, p.relative_to(stage.parent))

# ---- checks
size = zpath.stat().st_size
leaks = []
with zipfile.ZipFile(zpath) as z:
    for n in z.namelist():
        if n.endswith((".env",)) or "/.env" in n and not n.endswith(".env.example"):
            leaks.append(f"secret file name: {n}")
        if not n.endswith((".mp4", ".pdf", ".jpg", ".png", ".step", ".stl")):
            for m in SECRET.finditer(z.read(n)):
                tok = m.group(0).decode(errors="ignore")
                if not any(w.lower() in tok.lower() for w in FAKE_MARKERS) and "AAAAAAAA" not in tok:  # visibly fake test values are allowed
                    leaks.append(f"secret-looking text in {n}: {tok[:6]}...")
print(f"{zpath.name}: {size / 1e6:.2f} MB (limit {LIMIT / 1e6:.0f} MB), {len(z.namelist())} files")
if leaks:
    zpath.unlink()
    sys.exit("REFUSING: possible secret(s) found:\n  " + "\n  ".join(leaks))
if size >= LIMIT:
    sys.exit(f"over the 10 MB limit by {(size - LIMIT) / 1e6:.2f} MB: shrink the video or link the repo instead")
print("secret scan: clean; size: ok")
left = [t for t in ("TEAM_NAME", "REPO_LINK", "CONTRIBUTION_TO_FILL") if t in (Path(__file__).parent / "report.html").read_text()]
if left:
    print(f"WARNING: the report still contains placeholders {left}. Fill docs/team.json, then re-run build_report.py and this script.")
