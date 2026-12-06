from pathlib import Path

import pytest

from analyst.ingest.manifest import HEADER, ManifestError, load_manifest, save_manifest, select

REPO_MANIFEST = Path(__file__).parents[1] / "data" / "reports.yaml"
SHA = "a" * 64

VALID = f"""
reports:
  - company_id: volvo
    company: Volvo Group
    fiscal_year: 2025
    url: https://example.com/volvo-2025.pdf
  - company_id: seb
    company: SEB
    fiscal_year: 2025
    url: https://example.com/files/$FILE/SEB_Annual_Report_2025_ENG.pdf?open=1
    sha256: {SHA}
"""


def write(tmp_path, text):
    path = tmp_path / "reports.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_valid_manifest(tmp_path):
    reports = load_manifest(write(tmp_path, VALID))
    assert [r.doc_id for r in reports] == ["volvo-2025-en", "seb-2025-en"]
    assert reports[0].sha256 is None
    assert reports[1].sha256 == SHA


def test_missing_file(tmp_path):
    with pytest.raises(ManifestError, match="not found"):
        load_manifest(tmp_path / "missing.yaml")


@pytest.mark.parametrize("text", ["", "reports: {}", "- company_id: volvo"])
def test_manifest_needs_a_reports_list(tmp_path, text):
    with pytest.raises(ManifestError, match="'reports' list"):
        load_manifest(write(tmp_path, text))


def test_invalid_entry_is_reported_with_its_position(tmp_path):
    text = VALID.replace("fiscal_year: 2025", "fiscal_year: last year", 1)
    with pytest.raises(ManifestError, match="entry 1 is invalid"):
        load_manifest(write(tmp_path, text))


def test_duplicate_reports_are_rejected(tmp_path):
    text = VALID.replace("company_id: seb", "company_id: volvo")
    with pytest.raises(ManifestError, match="duplicate doc_id: volvo-2025-en"):
        load_manifest(write(tmp_path, text))


def test_save_round_trips_and_keeps_the_header(tmp_path):
    reports = load_manifest(write(tmp_path, VALID))
    out = tmp_path / "saved.yaml"
    save_manifest(out, reports)
    text = out.read_text(encoding="utf-8")
    assert text.startswith(HEADER)
    assert "doc_id" not in text
    assert "https://example.com/files/$FILE/SEB_Annual_Report_2025_ENG.pdf?open=1" in text
    assert load_manifest(out) == reports


def test_select_by_company_or_document(tmp_path):
    reports = load_manifest(write(tmp_path, VALID))
    assert select(reports, []) == reports
    assert [r.doc_id for r in select(reports, ["seb"])] == ["seb-2025-en"]
    assert [r.doc_id for r in select(reports, ["volvo-2025-en"])] == ["volvo-2025-en"]
    with pytest.raises(ManifestError, match="unknown report or company: nordea"):
        select(reports, ["nordea"])


def test_committed_manifest_has_two_pinned_english_reports_per_company():
    reports = load_manifest(REPO_MANIFEST)
    years = {}
    for report in reports:
        years.setdefault(report.company_id, set()).add(report.fiscal_year)
    assert len(years) == 8
    assert all(y == {2024, 2025} for y in years.values()), years
    assert all(r.language == "en" and r.sha256 for r in reports)
