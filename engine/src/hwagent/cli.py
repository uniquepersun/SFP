import json
import sys

import typer

from . import __version__

app = typer.Typer(no_args_is_help=False, pretty_exceptions_enable=False)  # errors reach main() below, never a stack dump


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    """SFP: prompt in, checked schematic, PCB, enclosure and product renders out. Run with no command to open the web app."""
    from .config import load_env

    load_env()  # API keys from a git-ignored .env, never from the command line
    if ctx.invoked_subcommand is None:
        from . import web
        web.serve()


@app.command()
def version() -> None:
    print(__version__)


@app.command()
def doctor(ping: bool = typer.Option(False, help="Send one tiny request to the configured model to prove the key works")) -> None:
    """Check suppliers, the CAD/EDA tools and which model keys are present (names only, never values)."""
    from . import config, llm, tools
    from .suppliers import ALL

    bad = False
    print("suppliers")
    for s in ALL:
        ok, detail = s.health()
        skipped = detail == "not configured"
        bad |= not ok and not skipped
        print(f"  {'SKIP' if skipped else 'OK  ' if ok else 'FAIL'} {s.name:8} {detail}")
    print("tools (hw setup installs or locates anything missing)")
    for name, f in tools.find_all().items():
        bad |= not f.ok
        where = f"{f.path}  [{f.source}]" if f.path else ""
        print(f"  {'OK  ' if f.ok else 'FAIL'} {tools.LABEL[name]:20} {f.version or '-':14} {where}")
        if f.problem:
            print(f"       problem: {f.problem}")
        if f.warning:
            print(f"       note: {f.warning}")
    print("models (key present?)")
    for prov, present in config.keys_present().items():
        print(f"  {'yes' if present else '-  '} {prov}")
    chain = llm.models_for("architecture")
    print(f"  configured chain: {', '.join(chain)}")
    if ping:
        try:
            r = llm.complete("intent", [{"role": "user", "content": "Reply with the single word OK."}], max_tokens=8)
            print(f"  PING OK: {r.choices[0].message.content.strip()[:40]!r}")
        except Exception as e:
            bad = True
            print(f"  PING FAIL: {str(e)[:400]}")
    raise typer.Exit(1 if bad else 0)


@app.command()
def plan(
    prompt: str,
    budget: float = typer.Option(None, help="Max BOM cost in USD, for all boards"),
    qty: int = typer.Option(1, help="Number of boards"),
    auto: bool = typer.Option(False, help="Skip the confirmation checkpoint"),
    offline: bool = typer.Option(False, help="Use cached supplier data only"),
    out: str = typer.Option("out/bom.md", help="Where to write the report"),
) -> None:
    """Prompt -> spec -> sourced, costed BOM."""
    from pathlib import Path

    from .cache import Cache
    from .report import markdown
    from .solver import solve
    from .spec import parse_intent

    spec = parse_intent(prompt, budget, qty)
    print(f"{spec.summary}\n" + "\n".join(f"  - {b.role}: {b.query} x{b.qty}" for b in spec.blocks))
    if not auto and not typer.confirm("Source parts for this?", default=True):
        raise typer.Exit(1)
    md = markdown(spec, solve(spec, Cache(), offline))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(md)
    print(md)


@app.command()
def build(
    design: str = typer.Argument(..., help="Design IR JSON (see examples/led.json)"),
    out: str = typer.Option("out", help="Output directory"),
    route: bool = typer.Option(False, help="Autoroute with Freerouting"),
) -> None:
    """Design IR -> KiCad schematic + PCB, with ERC and DRC reports."""
    from . import tools

    tools.preflight("kicad", *(["java", "freerouting"] if route else []))
    from pathlib import Path

    from . import erc, kicad_sch, pcb
    from .ir import Design

    d = Design.model_validate_json(Path(design).read_text())
    o = Path(out)
    for n in d.lonely_nets():
        print(f"WARN net {n} connects to a single pin")
    e = erc.run_erc(kicad_sch.write(d, o / f"{d.name}.kicad_sch"))
    board = pcb.build_pcb(d, o / f"{d.name}.kicad_pcb")
    if route:
        pcb.route(board)
    v = pcb.run_drc(board)
    for tag, rows in (("ERC", e), ("DRC", v)):
        for r in rows:
            print(f"{tag} {r['severity']:7} {r['type']}: {r['description']}")
    errs = sum(r["severity"] == "error" for r in e + v)
    print(f"{o}/{d.name}.kicad_sch + .kicad_pcb written, {errs} error(s)")
    raise typer.Exit(1 if errs else 0)


@app.command()
def case(
    pcb: str = typer.Argument(..., help="Board .kicad_pcb from `hw build`"),
    design: str = typer.Argument(..., help="Design IR JSON (edge hints place connector cutouts)"),
    out: str = typer.Option("out", help="Output directory"),
) -> None:
    """Board -> two-part enclosure (STEP + STL) with a physical fit check."""
    from . import tools

    tools.preflight("kicad")
    from pathlib import Path

    from . import enclosure
    from .ir import Design

    d = Design.model_validate_json(Path(design).read_text())
    res = enclosure.build(enclosure.read_geometry(Path(pcb)), d)
    files = enclosure.export(res, Path(out), d.name)
    w, h, z = res["overall"]
    print(f"case {w:.1f} x {h:.1f} x {z:.1f} mm; interference base {res['interference']['base']:.2f} mm3, lid {res['interference']['lid']:.2f} mm3")
    for f in files:
        print(f"  {f}")
    raise typer.Exit(1 if max(res["interference"].values()) > 0.01 else 0)


@app.command()
def render(
    pcb: str = typer.Argument(..., help="Board .kicad_pcb"),
    design: str = typer.Argument(..., help="Design IR JSON"),
    out: str = typer.Option("out/renders", help="Output directory"),
    views: str = typer.Option("hero,exploded,top", help="Comma list: hero,iso,front,back,left,right,top,top_open,low,exploded,open,closeup"),
    light: str = typer.Option("studio", help="studio | daylight | dramatic | catalog"),
    finish: str = typer.Option("graphite_smoked", help="graphite_smoked | white_clear | black_matte | aluminum | glossy_color | matte_color"),
    color: str = typer.Option(None, help="Hex colour, e.g. '#c0392b' (required for *_color finishes)"),
    bg: str = typer.Option("dark", help="dark | white | transparent (PNG with shadow only)"),
    quality: str = typer.Option("final", help="draft (fast preview) | final"),
) -> None:
    """Board + case -> product renders, with selectable views, lighting, finish and background (Blender)."""
    from . import tools

    tools.preflight("kicad", "blender")
    from pathlib import Path

    from . import enclosure
    from . import render as R
    from .ir import Design

    d = Design.model_validate_json(Path(design).read_text())
    geom = enclosure.read_geometry(Path(pcb))
    res = enclosure.build(geom, d)
    o = Path(out)
    enclosure.export(res, o, d.name)
    p = enclosure.Params()
    try:
        files = R.render(Path(pcb), o / f"{d.name}_base.stl", o / f"{d.name}_lid.stl", geom, p.floor + p.standoff,
                         res["overall"], o, views=[v.strip() for v in views.split(",")], light=light, finish=finish,
                         color=color, bg=bg, quality=quality, design=d)
    except ValueError as e:
        raise typer.BadParameter(str(e))
    for f in files:
        print(f)


@app.command()
def gallery(
    pcb: str = typer.Argument(..., help="Board .kicad_pcb"),
    design: str = typer.Argument(..., help="Design IR JSON"),
    out: str = typer.Option("out/gallery", help="Output directory"),
    quality: str = typer.Option("draft", help="draft (fast) | final"),
    bg: str = typer.Option("dark", help="dark | white | transparent"),
    quick: bool = typer.Option(False, help="Only 4 views per finish (front, corner, top, bottom)"),
) -> None:
    """Render the default gallery: glass, frosted, aluminium and plastic in several colours, from every angle."""
    from . import tools

    tools.preflight("kicad", "blender")
    from pathlib import Path

    from . import enclosure
    from . import render as R
    from .ir import Design

    d = Design.model_validate_json(Path(design).read_text())
    geom = enclosure.read_geometry(Path(pcb))
    res = enclosure.build(geom, d)
    o = Path(out)
    enclosure.export(res, o, d.name)
    p = enclosure.Params()
    views = ["corner_fr", "front", "top", "bottom"] if quick else R.GALLERY_VIEWS
    print(R.gallery(Path(pcb), o / f"{d.name}_base.stl", o / f"{d.name}_lid.stl", geom, p.floor + p.standoff,
                    res["overall"], o, design=d, quality=quality, views=views, bg=bg))


@app.command()
def design(
    prompt: str = typer.Argument(None, help="What to build. Leave empty to be asked."),
    out: str = typer.Option("", help="Output directory (default: a fresh folder per run under out/web, so runs never overwrite each other)"),
    auto: bool = typer.Option(False, help="Do not ask questions or confirmations: build straight from the prompt"),
    gallery: str = typer.Option("full", help="full (13 finishes x 10 views) | quick | none"),
    route: bool = typer.Option(True, help="Autoroute the PCB"),
    cost: bool = typer.Option(True, help="Add a cost estimate (BOM from cached JLC/LCSC data)"),
    open_results: bool = typer.Option(True, "--open/--no-open", help="Offer to open the results in the browser at the end"),
) -> None:
    """Describe a product; SFP asks what it needs, then designs it: schematic, PCB, enclosure, renders, cost, report."""
    from pathlib import Path

    from . import config, converse, pipeline, tools
    from .cliview import Reporter
    from .guardrails import Declined

    tools.preflight("kicad", *(["java", "freerouting"] if route else []), *(["blender"] if gallery != "none" else []))
    if not any(config.keys_present().values()):
        raise tools.SetupError("SFP needs a language model to understand your idea.", "Add a free API key with `sfp setup --keys` (a minute), then run this again.", "model")
    import time
    import uuid

    o = Path(out) if out else Path("out/web") / f"{time.strftime('%H%M%S')}-{uuid.uuid4().hex[:4]}"
    o.mkdir(parents=True, exist_ok=True)
    rep = Reporter(o)
    rep.say("SFP: from idea to a checked board, enclosure and product renders.\n", "bold cyan")
    text = prompt or rep.c.input("[bold]What would you like to build?[/bold] ").strip()
    history = [{"role": "user", "content": text}]
    try:
        while not auto:  # the conversation: ask until SFP has what it needs
            r = converse.clarify(history)
            if r["ready"]:
                if r["message"]:
                    rep.say(r["message"])
                break
            if r["message"]:
                rep.say(r["message"])
            history += [{"role": "assistant", "content": json.dumps({"questions": r["questions"]}), "questions_text": " / ".join(q["q"] for q in r["questions"])},
                        {"role": "user", "content": rep.ask_questions(r["questions"])}]
        brief = converse.brief_from(history) if not auto else text
        rep("stage", id="architecture", state="start")
        arch, design = pipeline.plan(brief, log=rep.log)
        res = pipeline.build(arch, design, o, auto=True, gallery=gallery, route=route, log=rep.log, cost=cost, emit=rep)
    except Declined as e:
        rep.stop()
        print(f"declined ({e.category}): {e.reason}")
        raise typer.Exit(2)
    except (pipeline.PipelineError, RuntimeError) as e:
        rep.stop()
        print(f"stopped: {e}")
        raise typer.Exit(1)
    rep.summary(res, design)
    if open_results and sys.stdin.isatty() and typer.confirm("Open the results in your browser?", default=True):
        from . import web
        web.serve(open_run=o)


@app.command()
def serve(port_arg: int = typer.Argument(None, metavar="[PORT]", help="Local port (same as --port)"), port: int = typer.Option(8765, help="Local port"), no_browser: bool = typer.Option(False, help="Do not open the browser")) -> None:
    """Open the SFP web app: chat with the agent, watch it build, browse the schematic, PCB, 3D board, renders, cost and report."""
    from . import web

    web.serve(port=port_arg or port, open_browser=not no_browser)


@app.command()
def setup(
    dry_run: bool = typer.Option(False, help="Show what would be done without installing or changing anything"),
    keys: bool = typer.Option(False, "--keys", help="Only walk through adding a language-model API key"),
    no_popups: bool = typer.Option(False, help="Use the terminal only (no windows)"),
) -> None:
    """Find what is installed, install what is missing (Homebrew or official downloads), and help add an API key."""
    import os

    from . import setup_cmd
    from .ui import UI

    if no_popups:
        os.environ["HW_NO_POPUP"] = "1"
    ui = UI()
    raise typer.Exit(setup_cmd.run_setup(ui, setup_cmd.Actions(ui, dry_run), keys_only=keys))


def main_entry() -> None:
    """Console entry point: expected problems get an explanation, unexpected ones a redacted report, never a bare traceback."""
    from . import crash, tools

    try:
        app()
    except tools.SetupError as e:
        crash.handle_setup_error(e)
        sys.exit(3)
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        crash.handle_crash(e, sys.argv)
        sys.exit(1)
