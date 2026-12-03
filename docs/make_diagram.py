"""Writes architecture.svg (the system diagram used in the report). Run: python3 docs/make_diagram.py"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "engine" / "eval"
N_CASES = len(json.loads((ROOT / "testset.json").read_text()))
N_SWEEP = json.loads((ROOT / "results" / "sweep.json").read_text())["summary"]["designs"]
W, H = 1040, 540
o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif">',
     '<defs><marker id="a" markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto"><path d="M0,0 L9,4.5 L0,9 z" fill="#475569"/></marker>'
     '<marker id="r" markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto"><path d="M0,0 L9,4.5 L0,9 z" fill="#ef4444"/></marker></defs>',
     f'<rect width="{W}" height="{H}" fill="#ffffff"/>']


def box(x, y, w, h, title, sub="", fill="#eef2ff", stroke="#6366f1", dash=False):
    d = ' stroke-dasharray="6 4"' if dash else ""
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="1.6"{d}/>')
    o.append(f'<text x="{x+w/2}" y="{y+22}" text-anchor="middle" font-size="13.5" font-weight="700" fill="#1e293b">{title}</text>')
    for i, line in enumerate(sub.split("|")):
        if line:
            o.append(f'<text x="{x+w/2}" y="{y+40+i*14}" text-anchor="middle" font-size="10.5" fill="#475569">{line}</text>')


def arrow(x1, y1, x2, y2, label="", red=False):
    c, m = ("#ef4444", "r") if red else ("#475569", "a")
    o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="1.7" marker-end="url(#{m})"/>')
    if label:
        o.append(f'<text x="{(x1+x2)/2}" y="{(y1+y2)/2-6}" text-anchor="middle" font-size="9.5" fill="#64748b">{label}</text>')


def path(d, red=False, dash=True):
    c, m = ("#ef4444", "r") if red else ("#475569", "a")
    o.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="1.4"{" stroke-dasharray=" + chr(34) + "4 3" + chr(34) if dash else ""} marker-end="url(#{m})"/>')


G, B, A, R = ("#ecfdf5", "#10b981"), ("#eff6ff", "#3b82f6"), ("#fffbeb", "#f59e0b"), ("#fef2f2", "#ef4444")
GREY = ("#f8fafc", "#94a3b8")
o.append('<text x="20" y="28" font-size="16" font-weight="700" fill="#0f172a">Idea-to-Hardware Agent: prompt in, fabrication-ready design and product renders out</text>')
box(20, 60, 140, 62, "User prompt", "plain-language idea|(optional look / budget)", *GREY)
box(200, 60, 190, 62, "Input guardrails", "empty / oversize / mains / medical|weapons screen, control chars", *R, dash=True)
box(430, 60, 230, 62, "Architect (LLM via LiteLLM)", "Groq / Gemini / OpenRouter / NVIDIA / local|picks blocks from a fixed catalog", *A)
box(700, 60, 150, 62, "Rule-based fallback", "no model reachable:|keyword architect", *GREY, dash=True)
box(880, 160, 140, 62, "Model refusal", "out of scope: decline,|nothing is built", *R, dash=True)
arrow(160, 91, 200, 91); arrow(390, 91, 430, 91); arrow(660, 91, 700, 91, "no model")
path("M545,60 L545,44 L950,44 L950,160", red=True)
o.append('<text x="750" y="40" font-size="9.5" fill="#ef4444">refuse</text>')
box(430, 160, 230, 62, "Validator + retry loop", "whitelist ids, deps, GPIO, params, caps|errors go back to the model (max 3)", *R, dash=True)
box(700, 160, 150, 62, "Design IR", "parts, pins, nets|single source of truth", *B)
arrow(545, 122, 545, 160); arrow(660, 191, 700, 191)
path("M430,200 L405,200 L405,100 L430,100", red=True)
box(20, 270, 175, 76, "Schematic + ERC", "KiCad symbols, net labels|kicad-cli ERC: errors stop the run", *G)
box(225, 270, 195, 76, "PCB", "annealing placement, edge rules|Freerouting (3 tries), GND pour, DRC|bigger board if unrouted", *G)
box(450, 270, 195, 76, "Enclosure (CadQuery)", "base + lid, connector cutouts|solid fit check vs board bodies", *G)
box(675, 270, 175, 76, "Renders (Blender)", "13 finishes x 10 views|glass, frosted, aluminium, plastic", *G)
box(880, 270, 140, 76, "Report", "checks, limits, notes|HTML gallery index", *G)
arrow(775, 222, 775, 246); arrow(775, 246, 107, 246); arrow(107, 246, 107, 270)
arrow(195, 308, 225, 308); arrow(420, 308, 450, 308); arrow(645, 308, 675, 308); arrow(850, 308, 880, 308)
box(20, 395, 280, 66, "Checkpoints (human in the loop)", "confirm architecture, confirm PCB|or --auto for fully autonomous runs", *GREY, dash=True)
box(330, 395, 330, 66, "Supplier layer (cached)", "JLC / LCSC (live) + Mouser / DigiKey (keys)|SQLite TTL cache, stale-on-error, health check", *B)
box(690, 395, 330, 66, "Evaluation harness", f"{N_CASES} labelled cases + {N_SWEEP}-design backend sweep|decision, guardrail and backend metrics", *A)
o.append('<text x="20" y="495" font-size="11" fill="#475569">Solid boxes: pipeline stages. Dashed red: guardrails. Dashed grey: optional or degraded paths. Every stage writes its artefact to disk and fails with a specific message.</text>')
o.append('<text x="20" y="513" font-size="11" fill="#475569">The LLM never sees or writes coordinates, pin numbers or file text: it only chooses catalog blocks and parameters. Deterministic tools do everything else.</text>')
o.append('</svg>')
Path(__file__).with_name("architecture.svg").write_text("\n".join(o))
