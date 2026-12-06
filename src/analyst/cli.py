"""The `analyst` command line. Pipeline commands are added step by step, see PLAN.md."""

import typer

from analyst import __version__
from analyst.config import get_settings

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """Question answering over annual reports with page-level citations."""


@app.command()
def info() -> None:
    """Show the version and the active settings."""
    typer.echo(f"analyst {__version__}")
    for name, value in get_settings().model_dump().items():
        typer.echo(f"  {name:<18} {value}")
