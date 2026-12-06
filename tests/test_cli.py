import hashlib

import httpx
import pytest
from typer.testing import CliRunner

from analyst import __version__
from analyst.cli import app
from analyst.config import get_settings
from analyst.ingest import download as dl
from analyst.ingest.manifest import load_manifest, save_manifest
from analyst.models import ReportRef

runner = CliRunner()
PDF = b"%PDF-1.7\n" + b"x" * 2000


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A manifest with two reports, settings pointing at tmp_path, and a fake network."""
    manifest = tmp_path / "reports.yaml"
    reports = [
        ReportRef(company_id=c, company=c.title(), fiscal_year=2025, url=f"https://x.test/{c}.pdf")
        for c in ("volvo", "seb")
    ]
    save_manifest(manifest, reports)
    monkeypatch.setenv("ANALYST_MANIFEST_PATH", str(manifest))
    monkeypatch.setenv("ANALYST_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    yield manifest
    get_settings.cache_clear()


def fake_network(monkeypatch, handler):
    monkeypatch.setattr(
        dl, "make_client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_info_shows_version_and_settings():
    result = runner.invoke(app, ["info"])
    assert result.exit_code == 0
    assert f"analyst {__version__}" in result.output
    assert "generation_model" in result.output


def test_download_pins_new_checksums(workspace, monkeypatch):
    fake_network(monkeypatch, lambda request: httpx.Response(200, content=PDF))
    result = runner.invoke(app, ["download"])
    assert result.exit_code == 0, result.output
    assert "Pinned 2 checksum(s)" in result.output
    assert {r.sha256 for r in load_manifest(workspace)} == {hashlib.sha256(PDF).hexdigest()}


def test_download_can_select_one_company(workspace, monkeypatch):
    fake_network(monkeypatch, lambda request: httpx.Response(200, content=PDF))
    result = runner.invoke(app, ["download", "--only", "seb"])
    assert result.exit_code == 0, result.output
    assert "seb-2025-en" in result.output
    assert "volvo-2025-en" not in result.output
    assert [r.sha256 is not None for r in load_manifest(workspace)] == [False, True]


def test_download_exits_non_zero_but_keeps_pins_of_reports_that_worked(workspace, monkeypatch):
    def handler(request):
        if "volvo" in str(request.url):
            return httpx.Response(403)
        return httpx.Response(200, content=PDF)

    fake_network(monkeypatch, handler)
    result = runner.invoke(app, ["download"])
    assert result.exit_code == 1
    assert "volvo-2025-en: HTTP 403" in result.output
    assert [r.sha256 is not None for r in load_manifest(workspace)] == [False, True]


def test_download_rejects_unknown_company(workspace):
    result = runner.invoke(app, ["download", "--only", "nordea"])
    assert result.exit_code == 2
    assert "unknown report or company: nordea" in result.output
