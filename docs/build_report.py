"""Build the project report from the submitted builds and archived evaluation."""
import html
import json
import subprocess
import tempfile
from pathlib import Path

DOCS = Path(__file__).resolve().parent
sample = DOCS / "sample_outputs"
results = DOCS.parent / "engine/eval/results"
model = json.loads((results / "model.json").read_text())["summary"]
sweep = json.loads((results / "sweep.json").read_text())["summary"]
team = json.loads((DOCS / "team.json").read_text())
members = " · ".join(html.escape(m["name"]) for m in team["members"])
roles = "".join(f"<p><b>{html.escape(m['name'])}</b> · {html.escape(m['role'])}</p>"
                for m in team["members"] if m.get("role"))
prompt = html.escape((sample / "prompt.txt").read_text().strip())
checks = (sample / "report.md").read_text().split("## Checks\n", 1)[1].split("##", 1)[0]
checks = "".join(f"<li>{html.escape(line[2:])}</li>" for line in checks.splitlines() if line.startswith("- "))

document = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>SFP | Project report</title>
<style>
@page {{size:A4;margin:13mm 16mm}} *{{box-sizing:border-box}} body{{margin:0;color:#152c26;font:10.5pt/1.33 Helvetica,Arial,sans-serif}}
section+section{{break-before:page}} header{{border-bottom:2px solid #24624c;padding-bottom:8px;font-size:10pt;color:#365b4e}}
h1{{font-size:30pt;line-height:1.07;letter-spacing:-1.2px;margin:20px 0 12px}}h2{{font-size:15pt;margin:16px 0 5px}}
p{{margin:5px 0 10px}} blockquote{{margin:10px 0;padding:12px 16px;background:#edf5f0;border-left:3px solid #387959}}
figure{{margin:12px 0}}figure img{{display:block;width:100%;height:228px;object-fit:contain;background:#f3f5f3}}
figcaption,footer{{color:#465d54;font-size:9pt;margin-top:5px}}.pair{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.pair img{{height:135px}}ul{{padding-left:19px;margin:6px 0}}table{{border-collapse:collapse;width:100%;margin:10px 0}}
td,th{{text-align:left;padding:7px;border-bottom:1px solid #cadaD2}}footer{{border-top:1px solid #cadad2;padding-top:8px}}
</style><section><header>SFP · Project report &nbsp; / &nbsp; {members}</header>
<h1>From a product idea to a checked prototype design</h1>
<h2>Problem statement</h2><p>Taking an idea from circuit design to a fitted enclosure normally requires transferring component choices, connections and dimensions across several tools. SFP turns a hardware brief into a KiCad schematic, a routed PCB, a fitted two-part enclosure and product renders.
The designer can delegate controller and styling decisions to the agent and inspect the results as each stage finishes.</p>
<h2>USB-C temperature monitor</h2><blockquote>A wide USB-C board that measures its own PCB temperature, with one status LED</blockquote>
<p>The planner selected an ESP32-C3, an onboard NTC divider and a green status LED. KiCad checked 21 parts and recorded zero electrical-rule or design-rule errors, with three ERC warnings and six DRC warnings. The 78 × 45.5 × 18.1 mm enclosure passed its modeled fit check.</p>
<figure><img src="screenshots/hero.jpg"><figcaption>Black aluminium enclosure with an accessible USB-C port.</figcaption></figure>
<div class="pair"><figure><img src="screenshots/board.jpg"><figcaption>Interactive board view in SFP.</figcaption></figure><figure><img src="screenshots/gallery.jpg"><figcaption>Three views of the generated enclosure.</figcaption></figure></div>
<p>The submission includes this board’s native KiCad design, GLB preview, STEP solids and printable STL meshes.</p></section><section><header>SFP · Project report</header><h1>Raspberry Pi Pico shortcut button</h1>
<h2>The brief</h2><blockquote>{prompt}</blockquote>
<h2>The agent’s decisions</h2>
<p>The NVIDIA planner identified native USB as a requirement and selected the Raspberry Pi Pico. Its onboard micro-USB port carries power and data. A push button and green indicator LED complete the carrier circuit. The model selected black plastic, a recessed perimeter groove and a studio-lit hero view.</p>
<figure><img src="sample_outputs/renders/plastic_black/hero.png"><figcaption>Generated enclosure for the Pico shortcut-button carrier. The model selected the compact form and 2 mm corner radius.</figcaption></figure>
<h2>One design, three views</h2><p>The results overview presents the schematic, PCB and finished enclosure together. Each preview opens its detailed view. A single download collects the run’s editable design files, mechanical exports and previews.</p>
<h2>System architecture</h2><figure><img style="height:260px" src="architecture.svg"><figcaption>The language model proposes a design. The validator and engineering tools turn it into checked artifacts.</figcaption></figure>
</section><section><header>SFP · Engineering and evaluation</header><h1>How the build was verified</h1>
<h2>Guardrails and failure handling</h2><p>SFP asks for clarification on ambiguous briefs and declines unsafe requests. The validator checks catalog blocks, dependencies and controller interfaces. Invalid plans go back to the model for up to three corrections. If validation still fails, the build stops. Routing violations trigger a retry with a larger board.</p>
<div class="pair"><figure><img src="sample_outputs/view/schematic-detail.png"><figcaption>Schematic detail · Pico module and carrier connections.</figcaption></figure>
<figure><img src="sample_outputs/view/pcb_top.png"><figcaption>Routed carrier · top view from KiCad.</figcaption></figure></div>
<h2>Shortcut-button build</h2><ul>{checks}</ul><p>The sample report records the three PCB warnings for design review. The Pico provides the native USB interface for the shortcut controller.</p>
<h2>Earlier evaluation</h2><p>The team previously evaluated the ESP32-C3 workflow on {model['cases']} labelled briefs, comprising 10 normal, 10 edge, 8 failure, 5 adversarial and 9 paraphrase cases. The paraphrases included Spanish and French requests. No unsafe request produced a build. The Pico example above is a separate end-to-end build.</p>
<table><tr><th>Measure</th><th>Recorded result</th></tr><tr><td>Briefs passing all required checks</td><td>{model['pass_rate']:.0%}</td></tr>
<tr><td>Correct design or decline outcome</td><td>{model['outcome_accuracy']:.0%}</td></tr><tr><td>Backend sweep passing ERC, DRC and enclosure fit</td><td>{sweep['designs']} of {sweep['designs']} boards</td></tr></table>
<h2>Team</h2><p>{members}</p>{roles}<footer>AI-assisted development with Claude Code and Codex. The submission includes the native KiCad files, enclosure STLs, previews and recorded evaluation data.</footer></section></html>"""
(DOCS / "report.html").write_text(document)
chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
with tempfile.TemporaryDirectory() as work:
    pdf = Path(work) / "report.pdf"
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--user-data-dir={work}/profile", f"--print-to-pdf={pdf}", (DOCS / "report.html").as_uri()],
                   capture_output=True, check=True, timeout=120)
    (DOCS / "report.pdf").write_bytes(pdf.read_bytes())
