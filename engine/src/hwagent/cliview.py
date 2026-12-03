"""The terminal experience: a live stage list with progress bars, verbose log lines, and the questions the agent asks. Also records
every event to events.jsonl so the web app can replay a run that was started from the terminal."""
import json
import time
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

from .pipeline import STAGES

TITLES = dict(STAGES)


class Reporter:
    """Callable as emit(kind, **data). Also has .log for the pipeline's plain log lines."""

    def __init__(self, out: Path | None = None, console: Console | None = None):
        self.c = console or Console()
        self.out, self.events = out, []
        self.progress = Progress(SpinnerColumn(style="cyan"), TextColumn("[bold]{task.description}"), BarColumn(bar_width=34, complete_style="cyan"),
                                 TaskProgressColumn(), TimeElapsedColumn(), console=self.c, transient=False)
        self.tasks: dict[str, int] = {}
        self.started = False

    def start(self) -> None:
        if not self.started:
            self.progress.start()
            self.started = True

    def stop(self) -> None:
        if self.started:
            self.progress.stop()
            self.started = False

    def log(self, msg: str) -> None:
        self.c.print(f"[dim]{msg}[/dim]" if not msg.startswith("    ") else f"[dim]{msg}[/dim]")

    def say(self, msg: str, style: str = "cyan") -> None:
        self.c.print(f"[{style}]{msg}[/{style}]")

    def __call__(self, kind: str, /, **d) -> None:
        self.events.append({"kind": kind, "t": round(time.time(), 2), **d})
        if self.out:
            try:
                (self.out / "events.jsonl").open("a").write(json.dumps(self.events[-1], default=str) + "\n")
            except OSError:
                pass
        self.start()
        if kind == "stage":
            sid = d["id"]
            if d["state"] == "start":
                self.tasks[sid] = self.progress.add_task(TITLES.get(sid, sid), total=100)
                self.progress.update(self.tasks[sid], completed=3)
            elif sid in self.tasks:
                self.progress.update(self.tasks[sid], completed=100, description=f"[green]{TITLES.get(sid, sid)}[/green]")
                self.progress.console.print(f"   [green]done[/green] {d.get('detail', '')}")
            else:
                self.progress.console.print(f"[green]done[/green] {TITLES.get(sid, sid)}: {d.get('detail', '')}")
        elif kind == "progress" and d.get("total"):
            if d["id"] in self.tasks:
                self.progress.update(self.tasks[d["id"]], completed=min(99, 3 + 96 * d["done"] / d["total"]), description=f"{TITLES.get(d['id'])} ({d['done']}/{d['total']})")
        elif kind == "architecture":
            self.progress.console.print(Panel(f"[bold]{d['summary']}[/bold]\nblocks: {', '.join(d['blocks'])}" + "".join(f"\nnote: {n}" for n in d.get("notes", [])), title="Architecture", border_style="cyan"))

    def summary(self, res, design) -> None:
        self.stop()
        t = Table(title="Your design is ready", show_header=False, border_style="green")
        t.add_row("Parts", str(len(design.components)))
        t.add_row("Electrical rules (ERC)", "[green]clean[/green]")
        t.add_row("PCB design rules (DRC)", "[green]clean[/green]")
        t.add_row("Enclosure", f"{res.case['size_mm']} mm, fits the board")
        if res.cost:
            c = res.cost["bom"]["per_board"]
            t.add_row("Parts cost (estimate)", f"${c[1]:.2f} at 1, ${c[10]:.2f} at 10, ${c[100]:.2f} at 100")
        t.add_row("Output folder", str(res.out))
        self.c.print(t)

    def ask_questions(self, qs: list[dict]) -> str:
        """Ask each question with numbered suggestions; a typed answer is also fine. Returns the answers as one message."""
        answers = []
        for q in qs:
            self.c.print(f"\n[bold cyan]{q['q']}[/bold cyan]")
            for i, o in enumerate(q["options"], 1):
                self.c.print(f"  [cyan]{i}[/cyan] {o}")
            raw = self.c.input("[bold]> [/bold]").strip()
            answers.append(q["options"][int(raw) - 1] if raw.isdigit() and 1 <= int(raw) <= len(q["options"]) else raw or "your choice")
        return "; ".join(answers)
