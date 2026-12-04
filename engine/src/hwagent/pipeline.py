"""The autonomous run: prompt -> architecture -> schematic -> PCB -> case -> renders -> report.
Checkpoints (human-in-the-loop) are a callback; `auto` skips them. Every stage fails loudly with what to look at."""
import json
from dataclasses import dataclass, field
import shutil
from pathlib import Path
from typing import Callable

from . import architect as A
from . import artifacts, cancel, guardrails, tools
from . import enclosure, erc, kicad_sch, llm, pcb
from . import render as R


class PipelineError(RuntimeError):
    pass


@dataclass
class Result:
    out: Path
    arch: A.Architecture
    design_path: Path
    erc: list = field(default_factory=list)
    drc: list = field(default_factory=list)
    case: dict = field(default_factory=dict)
    renders: Path | None = None
    cost: dict | None = None
    report: Path | None = None


def plan(prompt: str, complete=llm.complete, log: Callable[[str], None] = print):
    """Stage 1: prompt -> (architecture, design). Raises guardrails.Declined for unsafe or out-of-scope requests."""
    prompt = guardrails.screen_prompt(prompt)  # raises Declined for empty, oversized, mains, medical, weapons
    try:
        arch, design = A.architect(prompt, complete)
    except A.ModelUnavailable as e:
        raise tools.SetupError(f"No language model could be reached ({e}).", "Add a free API key with `sfp setup --keys`, then check it with `sfp doctor --ping`.", "model")
    return arch, design


STAGES = [("architecture", "Designing the architecture"), ("schematic", "Drawing the schematic and checking the electrical rules"),
          ("pcb", "Placing and routing the circuit board"), ("case", "Building the enclosure and checking the fit"),
          ("cost", "Pricing the parts"), ("renders", "Rendering the product gallery"), ("report", "Writing the report")]


def run(prompt: str, out: Path, auto: bool = True, confirm: Callable[[str], bool] = lambda m: True,
        complete=llm.complete, gallery: str = "full", route: bool = True, log: Callable[[str], None] = print,
        cost: bool = True) -> Result:
    """gallery: full (13 finishes x 10 views) | quick (4 views) | none."""
    log("1/6 architecture")
    arch, design = plan(prompt, complete, log)
    return build(arch, design, out, auto, confirm, gallery, route, log, cost)


def build(arch, design, out: Path, auto: bool = True, confirm: Callable[[str], bool] = lambda m: True,
          gallery: str = "full", route: bool = True, log: Callable[[str], None] = print, cost: bool = True, emit: Callable = lambda *a, **k: None) -> Result:
    """Stages 1b-6: write the architecture, then schematic, PCB, case, renders and report."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "architecture.json").write_text(arch.model_dump_json(indent=2))
    dpath = out / f"{design.name}.design.json"
    dpath.write_text(design.model_dump_json(indent=2))
    log(f"    {arch.summary}\n    blocks: {', '.join(b.id for b in arch.blocks)}")
    for n in arch.notes:
        log(f"    note: {n}")
    if not auto and not confirm("Proceed with this architecture?"):
        raise PipelineError("stopped at the architecture checkpoint")

    emit("stage", id="architecture", state="done", detail=arch.summary)
    emit("architecture", summary=arch.summary, blocks=[b.id for b in arch.blocks], notes=arch.notes)
    cancel.check()
    emit("stage", id="schematic", state="start")
    log("2/6 schematic + ERC")
    res = Result(out, arch, dpath)
    res.erc = erc.run_erc(kicad_sch.write(design, out / f"{design.name}.kicad_sch"))
    errs = [v for v in res.erc if v["severity"] == "error"]
    if errs:
        raise PipelineError(f"ERC found {len(errs)} error(s); first: {errs[0]['description']}")

    emit("stage", id="schematic", state="done", detail=f"{len(design.components)} parts, electrical rules clean")
    sv = artifacts.schematic_svg(out / f"{design.name}.kicad_sch", out)
    sv and emit("artifact", what="schematic", path=str(sv.relative_to(out)), label="Schematic")
    cancel.check()
    emit("stage", id="pcb", state="start")
    log("3/6 PCB: placement" + (" + routing" if route else "") + " + DRC")
    board, scale = out / f"{design.name}.kicad_pcb", 1.9
    for attempt in range(3):  # a dense board that will not route gets more room, twice, before we give up
        board = pcb.build_pcb(design, board, area_scale=scale)
        if route:
            pcb.route(board)
        res.drc = pcb.run_drc(board)
        derrs = [v for v in res.drc if v["severity"] == "error" and (route or v["type"] != "unconnected_items")]  # unrouted is expected without routing
        if not derrs or any(v["type"] not in {"unconnected_items", "track_width"} for v in derrs) or attempt == 2:
            break
        scale *= 1.35
        log(f"    {len(derrs)} routing violation(s); retrying with a larger board")
    if derrs:
        raise PipelineError(f"DRC found {len(derrs)} error(s); first: {derrs[0]['type']}: {derrs[0]['description']}")
    if not auto and not confirm("PCB is DRC-clean. Continue to the enclosure?"):
        raise PipelineError("stopped at the PCB checkpoint")

    emit("stage", id="pcb", state="done", detail="placed, routed, design rules clean")
    for fn, kind, label in ((artifacts.pcb_png, "pcb", "PCB"), (artifacts.board_glb, "model", "3D board")):
        f = fn(board, out)
        f and emit("artifact", what=kind, path=str(f.relative_to(out)), label=label)
    cancel.check()
    emit("stage", id="case", state="start")
    log("4/6 enclosure + fit check")
    geom = enclosure.read_geometry(board)
    built = enclosure.build(geom, design)
    clash = max(built["interference"].values())
    if clash > 0.01:
        raise PipelineError(f"enclosure interferes with the board ({clash:.2f} mm3); check part heights")
    enclosure.export(built, out, design.name)
    if cost:
        try:
            from . import costing
            res.cost = costing.estimate(design, built["base"].val().Volume(), built["lid"].val().Volume())
            log(f"    cost estimate: ${res.cost['bom']['per_board'][1]:.2f} BOM per board at 1, ${res.cost['bom']['per_board'][100]:.2f} at 100")
        except Exception as e:  # an estimate must never fail a design
            log(f"    cost estimate skipped ({type(e).__name__}: {str(e)[:80]})")
    res.case = {"size_mm": [round(v, 1) for v in built["overall"]], "interference_mm3": clash}
    p = enclosure.Params()

    emit("stage", id="case", state="done", detail=f"{res.case['size_mm']} mm, no interference with the board")
    for ext in ("step", "stl"):
        for part in ("base", "lid"):
            fp = out / f"{design.name}_{part}.{ext}"
            fp.exists() and emit("artifact", what="case", path=fp.name, label=f"Enclosure {part} .{ext}")
    if res.cost:
        emit("cost", data=res.cost)
    emit("stage", id="cost", state="done", detail=(f"${res.cost['bom']['per_board'][1]:.2f} per board at 1, ${res.cost['bom']['per_board'][100]:.2f} at 100") if res.cost else "estimate unavailable")
    cancel.check()
    emit("stage", id="renders", state="start")
    rp = arch.render
    n_var = (len(rp.finishes) or 13) if rp else 13
    n_views = (len(rp.views) or 10) if rp else (10 if gallery == "full" else 4)
    total = 0 if gallery == "none" else n_var * n_views
    emit("progress", id="renders", done=0, total=total)
    shutil.rmtree(out / "renders", ignore_errors=True)  # a reused output folder must not show an older design's renders
    _watch = _watch_renders(out / "renders", emit, total)
    log(f"5/6 renders ({gallery})")
    try:
        if gallery != "none":
            base, lid, zb = out / f"{design.name}_base.stl", out / f"{design.name}_lid.stl", p.floor + p.standoff
            rp = arch.render
            if rp is None:  # nothing asked for: show every material family in every colour from every angle
                views = R.GALLERY_VIEWS if gallery == "full" else ["corner_fr", "front", "top", "bottom"]
                res.renders = R.gallery(board, base, lid, geom, zb, built["overall"], out / "renders", design=design,
                                        quality="preview", views=views)
            else:
                gal = R.default_gallery()
                variants = {f: gal[f] for f in rp.finishes} or gal
                views = rp.views or R.GALLERY_VIEWS
                res.renders = R.gallery(board, base, lid, geom, zb, built["overall"], out / "renders", design=design,
                                        quality="preview", views=views, variants=variants, bg=rp.bg, light=rp.light)

    finally:
        _watch()
    emit("stage", id="renders", state="done", detail="gallery ready")
    cancel.check()
    emit("stage", id="report", state="start")
    log("6/6 report")
    res.report = write_report(res, design)
    emit("stage", id="report", state="done", detail="report written")
    emit("done", out=str(out))
    log(f"done: {res.report}")
    return res


def write_report(res: Result, design) -> Path:
    warns = [v for v in res.erc + res.drc if v["severity"] == "warning"]
    lines = [f"# {design.name}", "", res.arch.summary, "", "## Blocks", *[f"- {b.id} {b.params or ''}" for b in res.arch.blocks],
             "", "## Checks",
             f"- ERC: {sum(v['severity'] == 'error' for v in res.erc)} errors, {sum(v['severity'] == 'warning' for v in res.erc)} warnings",
             f"- DRC: {sum(v['severity'] == 'error' for v in res.drc)} errors, {sum(v['severity'] == 'warning' for v in res.drc)} warnings",
             f"- Enclosure: {res.case['size_mm']} mm, fit interference {res.case['interference_mm3']:.2f} mm3",
             f"- Components: {len(design.components)}", ""]
    if res.arch.notes:
        lines += ["## Notes from the architect", *[f"- {n}" for n in res.arch.notes], ""]
    lines += ["## Engineering review", "- The fit check uses footprint-based component height estimates.",
              *(["- Verify ESP32 strapping-pin pull-ups against the module datasheet."] if any(c.antenna for c in design.components) else []),
              "- Placement and routing are automatic: review the PCB before ordering.", ""]
    if res.cost:
        from . import costing
        lines += [costing.markdown(res.cost)]
    if res.renders:
        lines += ["## Renders", f"Open {res.renders.relative_to(res.out)}", ""]
    if warns:
        lines += [f"## Warnings ({len(warns)})", *sorted({f"- {v['type']}: {v['description']}" for v in warns})[:10], ""]
    path = res.out / "report.md"
    path.write_text("\n".join(lines))
    return path


def _watch_renders(rdir: Path, emit, total: int = 0):
    """Announce each render as Blender writes it (one process renders them all). Returns a function that stops watching."""
    import threading
    import time
    stop, seen = threading.Event(), set()

    def scan():
        for p in sorted(rdir.glob("*/*.png")):
            if p not in seen:
                seen.add(p)
                emit("artifact", what="render", path=str(p.relative_to(rdir.parent)), label=f"{p.parent.name.replace('_', ' ')} / {p.stem.replace('_', ' ')}")
                emit("progress", id="renders", done=len(seen), total=total)

    def loop():
        while not stop.is_set():
            scan()
            time.sleep(1.5)
    t = threading.Thread(target=loop, daemon=True)
    t.start()

    def finish():
        stop.set()
        t.join(timeout=3)
        scan()
    return finish
