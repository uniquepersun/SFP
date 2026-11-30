import typer

from . import __version__

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Idea-to-hardware agent."""


@app.command()
def version() -> None:
    print(__version__)


@app.command()
def doctor() -> None:
    """Check that each supplier endpoint is up and working."""
    from .suppliers import ALL

    bad = False
    for s in ALL:
        ok, detail = s.health()
        skipped = detail == "not configured"
        bad |= not ok and not skipped
        print(f"{'SKIP' if skipped else 'OK  ' if ok else 'FAIL'} {s.name:8} {detail}")
    raise typer.Exit(1 if bad else 0)
