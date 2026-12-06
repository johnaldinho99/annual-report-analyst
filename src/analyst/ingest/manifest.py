"""The report manifest (data/reports.yaml): which annual reports the index covers.

The file is edited by hand. `analyst download` adds the sha256 of each file the first
time it is downloaded, so later downloads prove they got the same bytes. That matters
because eval labels point to page numbers in these exact files.
"""

from collections import Counter
from pathlib import Path

import yaml
from pydantic import ValidationError

from analyst.models import ReportRef

HEADER = """\
# Annual reports covered by the index. Edit by hand; `analyst download` adds sha256.
# A pinned sha256 fixes the exact file that eval page labels refer to. If a company
# republishes a report, the download fails until the pin is checked and updated.
# fiscal_year is the year in which the fiscal year ends.
"""


class ManifestError(ValueError):
    """The manifest is missing, malformed or inconsistent."""


def load_manifest(path: Path) -> list[ReportRef]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ManifestError(f"{path}: not found") from exc
    entries = data.get("reports") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise ManifestError(f"{path}: expected a top-level 'reports' list")

    reports = []
    for number, entry in enumerate(entries, start=1):
        try:
            reports.append(ReportRef.model_validate(entry))
        except ValidationError as exc:
            raise ManifestError(f"{path}: entry {number} is invalid:\n{exc}") from exc

    counts = Counter(report.doc_id for report in reports)
    duplicates = sorted(doc_id for doc_id, count in counts.items() if count > 1)
    if duplicates:
        raise ManifestError(f"{path}: duplicate doc_id: {', '.join(duplicates)}")
    return reports


def save_manifest(path: Path, reports: list[ReportRef]) -> None:
    entries = [
        report.model_dump(mode="json", exclude={"doc_id"}, exclude_none=True) for report in reports
    ]
    body = yaml.safe_dump({"reports": entries}, sort_keys=False, allow_unicode=True, width=1000)
    path.write_text(HEADER + body, encoding="utf-8")


def select(reports: list[ReportRef], keys: list[str]) -> list[ReportRef]:
    """Reports whose doc_id or company_id is in keys, or all reports when keys is empty."""
    if not keys:
        return reports
    known = {r.doc_id for r in reports} | {r.company_id for r in reports}
    unknown = sorted(set(keys) - known)
    if unknown:
        raise ManifestError(f"unknown report or company: {', '.join(unknown)}")
    return [r for r in reports if r.doc_id in keys or r.company_id in keys]
