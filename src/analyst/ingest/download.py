"""Download the reports in the manifest, verify pinned checksums and report new ones.

A file is streamed to `<doc_id>.pdf.part` and only renamed into place once it is a PDF
whose sha256 matches the pin, so a failed or changed download never replaces a good copy.
"""

import hashlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx

from analyst.models import ReportRef

# Some investor-relations sites refuse requests without a browser-like User-Agent.
# The value is generic on purpose: it identifies neither the project nor its user.
USER_AGENT = "Mozilla/5.0 (compatible; pdf-downloader)"
PDF_MAGIC = b"%PDF-"
CHUNK_SIZE = 1 << 20


class DownloadError(RuntimeError):
    """A report could not be downloaded or did not verify."""


class ChecksumMismatch(DownloadError):
    """The file's sha256 differs from the pinned one."""


@dataclass(frozen=True)
class Result:
    doc_id: str
    path: Path
    sha256: str
    size: int
    downloaded: bool  # False when the local copy was reused
    pinned: bool  # True when the manifest had no sha256 for this report yet


def make_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=httpx.Timeout(120.0, connect=15.0),
        transport=httpx.HTTPTransport(retries=2),
    )


def download_reports(
    reports: Iterable[ReportRef], raw_dir: Path, client: httpx.Client, *, force: bool = False
) -> Iterator[Result | DownloadError]:
    """Download each report and yield its result or its error, then carry on."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    for report in reports:
        try:
            yield download_report(report, raw_dir, client, force=force)
        except DownloadError as exc:
            yield exc


def download_report(
    report: ReportRef, raw_dir: Path, client: httpx.Client, *, force: bool = False
) -> Result:
    target = raw_dir / f"{report.doc_id}.pdf"
    if target.exists() and not force:
        digest = sha256_of(target)
        _verify(report, digest, "the local copy differs from the pin; run again with --force")
        return _result(report, target, digest, downloaded=False)

    part = target.with_name(target.name + ".part")
    try:
        digest = _fetch(report, part, client)
        _verify(report, digest, "the published file has changed; check it, then update the pin")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return _result(report, target, digest, downloaded=True)


def sha256_of(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _fetch(report: ReportRef, part: Path, client: httpx.Client) -> str:
    digest = hashlib.sha256()
    seen_data = False
    try:
        with client.stream("GET", str(report.url)) as response:
            response.raise_for_status()
            with part.open("wb") as file:
                for chunk in response.iter_bytes(CHUNK_SIZE):
                    if not seen_data and not chunk.startswith(PDF_MAGIC):
                        content_type = response.headers.get("content-type", "unknown")
                        raise DownloadError(
                            f"{report.doc_id}: {report.url} did not return a PDF "
                            f"(content-type {content_type})"
                        )
                    seen_data = True
                    digest.update(chunk)
                    file.write(chunk)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        raise DownloadError(f"{report.doc_id}: HTTP {status} from {report.url}") from exc
    except httpx.HTTPError as exc:
        raise DownloadError(f"{report.doc_id}: {type(exc).__name__} for {report.url}") from exc
    if not seen_data:
        raise DownloadError(f"{report.doc_id}: empty response from {report.url}")
    return digest.hexdigest()


def _verify(report: ReportRef, digest: str, hint: str) -> None:
    if report.sha256 is not None and digest != report.sha256:
        raise ChecksumMismatch(
            f"{report.doc_id}: sha256 {digest[:12]}... does not match the pinned "
            f"{report.sha256[:12]}...: {hint}"
        )


def _result(report: ReportRef, path: Path, digest: str, *, downloaded: bool) -> Result:
    return Result(
        doc_id=report.doc_id,
        path=path,
        sha256=digest,
        size=path.stat().st_size,
        downloaded=downloaded,
        pinned=report.sha256 is None,
    )
