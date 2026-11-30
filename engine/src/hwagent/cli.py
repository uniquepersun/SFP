import typer

from . import __version__

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Idea-to-hardware agent."""


@app.command()
def version() -> None:
    print(__version__)
