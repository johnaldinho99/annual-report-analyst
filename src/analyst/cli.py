"""The `analyst` command line. Pipeline commands are added step by step, see PLAN.md."""

from typing import Annotated

import typer

from analyst import __version__
from analyst.config import get_settings
from analyst.ingest import download as dl
from analyst.ingest.manifest import ManifestError, load_manifest, save_manifest, select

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


@app.command()
def download(
    only: Annotated[
        list[str] | None,
        typer.Option("--only", help="A doc_id or company_id. Repeat to select several."),
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Download again even if the file exists.")
    ] = False,
) -> None:
    """Download the reports in the manifest, verify checksums and pin new ones."""
    settings = get_settings()
    try:
        reports = load_manifest(settings.manifest_path)
        selected = select(reports, only or [])
    except ManifestError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from exc

    pins: dict[str, str] = {}
    failures = 0
    with dl.make_client() as client:
        for outcome in dl.download_reports(selected, settings.raw_dir, client, force=force):
            if isinstance(outcome, dl.DownloadError):
                failures += 1
                typer.echo(f"FAILED  {outcome}", err=True)
                continue
            action = "downloaded" if outcome.downloaded else "cached"
            check = "pinned" if outcome.pinned else "verified"
            typer.echo(f"{outcome.doc_id:<24} {action:<10} {check:<8} {outcome.size / 1e6:5.1f} MB")
            if outcome.pinned:
                pins[outcome.doc_id] = outcome.sha256

    if pins:
        pinned = [r.model_copy(update={"sha256": pins.get(r.doc_id, r.sha256)}) for r in reports]
        save_manifest(settings.manifest_path, pinned)
        typer.echo(
            f"Pinned {len(pins)} checksum(s) in {settings.manifest_path}. Commit the change."
        )
    if failures:
        raise typer.Exit(1)
