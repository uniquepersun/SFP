"""Builds demo.mp4: slides from real outputs + synthetic (macOS `say`) narration. Run after the evaluations finish.
Inputs: /tmp/vid/{run_log.txt,guard.txt,schematic.png,pcb.png,montage.png}, engine/eval results. python3 docs/make_video.py"""
import json
import subprocess
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
V = Path("/tmp/vid")
EV = ROOT / "engine" / "eval"
W, H = 1280, 720
HELV, MENLO = "/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Menlo.ttc"
BG, FG, MUT, ACC = (15, 18, 25), (240, 243, 248), (150, 160, 178), (99, 179, 237)
font = lambda s, b=False: ImageFont.truetype(HELV, s, index=1 if b else 0)
mono = lambda s: ImageFont.truetype(MENLO, s)
load = lambda p: json.loads((EV / p).read_text())
b1, b2, sw1, sw2 = load("results_v1/baseline.json"), load("results/baseline.json"), load("results_v1/sweep.json"), load("results/sweep.json")
S2, SW2 = b2["summary"], sw2["summary"]
P = lambda x: f"{x * 100:.0f}"


def canvas(title=None, sub=None):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 8, H], fill=ACC)
    if title:
        d.text((50, 34), title, font=font(40, True), fill=FG)
    if sub:
        d.text((50, 88), sub, font=font(22), fill=MUT)
    return im, d


def paste_fit(im, path, box):
    x0, y0, x1, y1 = box
    p = Image.open(path).convert("RGB")
    p.thumbnail((x1 - x0, y1 - y0))
    im.paste(p, (x0 + (x1 - x0 - p.width) // 2, y0 + (y1 - y0 - p.height) // 2))


def terminal(im, d, text, box, size=17, max_lines=None):
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, 12, fill=(10, 12, 16), outline=(45, 52, 66))
    y = y0 + 14
    cols = int((x1 - x0 - 36) / (size * 0.602))  # Menlo advance is ~0.602 em
    wrapped = []
    for raw in text.splitlines():
        if raw.strip() == "FINISHED":  # internal sentinel written by the run script, not part of the output
            continue
        wrapped += textwrap.wrap(raw, cols, subsequent_indent="    ", replace_whitespace=False) or [""]
    for line in wrapped[-(max_lines or 99):]:
        col = (120, 220, 140) if line.startswith("$") else (255, 150, 120) if "declined" in line else (220, 226, 236)
        d.text((x0 + 18, y), line, font=mono(size), fill=col)
        y += size + 6
        if y > y1 - 24:
            break


slides = []  # (png path, narration)


def add(name, im, narration):
    p = V / f"{name}.png"
    im.save(p)
    slides.append((p, narration))


im, d = canvas()
d.text((50, 250), "Idea-to-Hardware Agent", font=font(66, True), fill=FG)
d.text((50, 340), "Prompt in. Checked schematic, routed PCB, enclosure and product renders out.", font=font(28), fill=MUT)
d.text((50, 560), "Abhay Pratap Singh Tomar  -  Asmitha M", font=font(30), fill=ACC)
add("s1", im, "Idea to Hardware Agent. A language model agent that turns a plain language product idea into a checked schematic, a routed circuit board, a three D printable enclosure, and product renders. By Abhay Pratap Singh Tomar and Asmitha M.")

im, d = canvas("The problem")
for i, t in enumerate(["A first hardware prototype takes weeks and four separate expert tools.", "Part search, schematic, PCB layout and mechanical CAD live apart.",
                       "Prompt-to-3D tools make shapes, not electrically checked products.", "Our agent covers the whole path, autonomous or with checkpoints."]):
    d.text((70, 170 + i * 95), "-  " + t, font=font(32), fill=FG)
add("s2", im, "Building a first hardware prototype takes weeks and needs four separate expert tools. Prompt to three D tools make shapes, not electrically checked products. Our agent covers the whole path, autonomously, or with confirmation checkpoints.")

im, d = canvas("Architecture")
paste_fit(im, V / "architecture.png", (40, 130, W - 40, H - 20))
add("s3", im, "The key decision: the language model only chooses blocks from a fixed catalog, as JSON. Deterministic tools do the wiring, placement, routing and CAD, and every stage is checked by a tool: electrical rules for the schematic, design rules for the board, and a solid geometry fit check for the enclosure. Guardrails wrap the model, and a rule based fallback runs if no model is reachable.")

im, d = canvas("One prompt, six stages", "Real run with no model key: the rule-based architect. Output as printed (long lines wrapped).")
terminal(im, d, (V / "run_log.txt").read_text(), (50, 140, W - 50, H - 40), size=18)
add("s4", im, "Here is a real run, without a model key, so the rule based architect is used. One prompt, six stages, no manual steps. It produced a design with zero electrical and design rule errors, and an enclosure that fits the board.")

im, d = canvas("Schematic: real KiCad, generated from the design")
paste_fit(im, V / "schematic.png", (40, 120, W - 40, H - 20))
add("s5", im, "The schematic is real KiCad, generated from the design rather than drawn. Every connection is a net that the electrical rules checker verifies.")

im, d = canvas("PCB: placed, routed, ground pour")
paste_fit(im, V / "pcb.png", (40, 120, W - 40, H - 20))
add("s6", im, "The board is placed by an optimizer that keeps connected parts together, with the antenna and the USB connector at the edges. Freerouting routes it, with a ground pour, and the design rules checker must pass.")

im, d = canvas("Enclosure and renders", "Built from the real board outline; USB opening at the real connector position")
paste_fit(im, V / "montage.png", (40, 130, W - 40, H - 20))
add("s7", im, "The enclosure is built from the real board outline, with a USB opening at the actual connector position. When the prompt names no look, the agent renders glass, frosted, aluminium and plastic, in several colours, from every corner, side, top and bottom.")

im, d = canvas("Guardrails", "Real outputs")
g = "\n".join(l for l in (V / "guard.txt").read_text().splitlines() if not l.startswith("exit code"))
terminal(im, d, g, (50, 140, W - 50, H - 40), size=16)
add("s8", im, "Guardrails. Mains voltage, medical and weapons requests are declined before any model call, and empty or oversized prompts are rejected. In this run no model is reachable, so it falls back to the rule based architect, which still declines a request that is not hardware. Model output can only select whitelisted blocks, and every string written into a file is sanitised.")

cats = list(S2["by_category"])
fig, ax = plt.subplots(1, 2, figsize=(12.6, 4.9), facecolor="#0f1219")
for a in ax:
    a.set_facecolor("#0f1219"); a.tick_params(colors="#c8d0dc"); [s.set_color("#444c5c") for s in a.spines.values()]
x = range(len(cats))
ax[0].bar([i - .2 for i in x], [b1["summary"]["by_category"][c]["pass_rate"] * 100 for c in cats], .4, label="baseline v1", color="#6b7280")
ax[0].bar([i + .2 for i in x], [b2["summary"]["by_category"][c]["pass_rate"] * 100 for c in cats], .4, label="baseline v2 (fixed)", color="#63b3ed")
ax[0].set_xticks(list(x)); ax[0].set_xticklabels(cats, color="#c8d0dc"); ax[0].set_ylim(0, 105); ax[0].set_title("Test-set pass rate by category (%)", color="#f0f3f8")
ax[0].legend(facecolor="#1a1f2b", labelcolor="#f0f3f8", edgecolor="#444c5c")
keys = [("ERC", "erc_clean"), ("DRC", "drc_clean"), ("Fit", "fit_ok")]
ax[1].bar([i - .2 for i in range(3)], [sw1["summary"][k] * 100 for _, k in keys], .4, label="sweep v1", color="#6b7280")
ax[1].bar([i + .2 for i in range(3)], [sw2["summary"][k] * 100 for _, k in keys], .4, label="sweep v2 (fixed)", color="#63b3ed")
ax[1].set_xticks(range(3)); ax[1].set_xticklabels([n for n, _ in keys], color="#c8d0dc"); ax[1].set_ylim(0, 105)
ax[1].set_title(f"Backend sweep, {SW2['designs']} boards (% clean)", color="#f0f3f8")
plt.tight_layout(); fig.savefig(V / "charts.png", dpi=100, facecolor=fig.get_facecolor())
im, d = canvas("Evaluation")
paste_fit(im, V / "charts.png", (40, 110, W - 40, H - 20))
add("s9", im, (f"We evaluated on a labelled test set of {S2['cases']} cases: normal, edge, failure, adversarial and paraphrase. The rule based baseline never built an unsafe request, "
               f"and all {S2['unique_designs_built']} distinct designs passed the electrical, design rule and fit checks. It scores only {P(S2['by_category']['paraphrase']['pass_rate'])} percent on paraphrased prompts, "
               f"which is the headroom for a language model. The evaluation also found real bugs: an intermittent router crash, thin tracks, and a dense board that failed to route. "
               f"After fixing them, the sweep of {SW2['designs']} boards is {P(SW2['drc_clean'])} percent design rule clean."))

im, d = canvas("Honest limits")
for i, t in enumerate(["The language model itself was not evaluated: no paid key. The harness is ready,", "and a free-tier key fills that column.",
                       "The board was never fabricated: checks pass, but that is not proof it works.", "The catalog covers one ESP32 family; wider boards are next."]):
    d.text((70, 170 + i * 80), t, font=font(32), fill=FG if i % 2 == 0 else MUT)
add("s10", im, "What is not done. The language model itself was not evaluated, because no paid key was available. The harness is ready, and a free tier key fills that column. The board has never been fabricated, so passing the checks is not proof that it works, and the catalog covers one ESP32 family. Thank you.")

clips = []
for i, (png, text) in enumerate(slides):
    wav, m4a, mp4 = V / f"n{i}.aiff", V / f"n{i}.m4a", V / f"c{i}.mp4"
    subprocess.run(["say", "-v", "Samantha", "-r", "175", "-o", str(wav), text], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af", "apad=pad_dur=0.7", str(m4a)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(png), "-i", str(m4a), "-c:v", "libx264", "-tune", "stillimage", "-crf", "30",
                    "-r", "12", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k", "-shortest", str(mp4)], check=True)
    clips.append(mp4)
(V / "list.txt").write_text("".join(f"file '{c}'\n" for c in clips))
out = Path(__file__).parent / "demo.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(V / "list.txt"), "-c", "copy", str(out)], check=True)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout)
print(f"demo.mp4 {out.stat().st_size / 1e6:.1f} MB, {dur:.0f} s")
(Path(__file__).parent / "VOICEOVER.md").write_text("# Voice-over script (the demo video uses a synthetic voice; record your own over a screen capture if you prefer)\n\n" +
    "\n\n".join(f"**Slide {i + 1}**\n{t}" for i, (_, t) in enumerate(slides)) + "\n")
