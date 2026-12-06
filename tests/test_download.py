import hashlib

import httpx
import pytest

from analyst.ingest.download import (
    ChecksumMismatch,
    DownloadError,
    Result,
    download_report,
    download_reports,
)
from analyst.models import ReportRef

PDF = b"%PDF-1.7\n" + b"x" * 5000
PDF_SHA = hashlib.sha256(PDF).hexdigest()
OTHER_PDF = b"%PDF-1.7\n" + b"y" * 5000


def make_report(company_id="volvo", sha256=None):
    return ReportRef(
        company_id=company_id,
        company=company_id.title(),
        fiscal_year=2025,
        url=f"https://example.com/{company_id}-2025.pdf",
        sha256=sha256,
    )


def serving(content=PDF, status=200, content_type="application/pdf"):
    def handler(request):
        return httpx.Response(status, content=content, headers={"content-type": content_type})

    return httpx.Client(transport=httpx.MockTransport(handler))


def no_network():
    def handler(request):
        raise AssertionError(f"unexpected request to {request.url}")

    return httpx.Client(transport=httpx.MockTransport(handler))


def files_in(path):
    return sorted(p.name for p in path.iterdir())


def test_new_report_is_downloaded_and_its_checksum_reported_for_pinning(tmp_path):
    result = download_report(make_report(), tmp_path, serving())
    assert result.downloaded and result.pinned
    assert result.sha256 == PDF_SHA
    assert (tmp_path / "volvo-2025-en.pdf").read_bytes() == PDF
    assert files_in(tmp_path) == ["volvo-2025-en.pdf"]


def test_pinned_report_is_verified(tmp_path):
    result = download_report(make_report(sha256=PDF_SHA), tmp_path, serving())
    assert result.downloaded and not result.pinned


def test_local_copy_is_reused_without_network(tmp_path):
    (tmp_path / "volvo-2025-en.pdf").write_bytes(PDF)
    result = download_report(make_report(sha256=PDF_SHA), tmp_path, no_network())
    assert not result.downloaded
    assert result.size == len(PDF)


def test_local_copy_that_differs_from_the_pin_fails(tmp_path):
    (tmp_path / "volvo-2025-en.pdf").write_bytes(OTHER_PDF)
    with pytest.raises(ChecksumMismatch, match="--force"):
        download_report(make_report(sha256=PDF_SHA), tmp_path, no_network())


def test_changed_remote_file_never_replaces_the_verified_copy(tmp_path):
    (tmp_path / "volvo-2025-en.pdf").write_bytes(PDF)
    with pytest.raises(ChecksumMismatch, match="published file has changed"):
        download_report(make_report(sha256=PDF_SHA), tmp_path, serving(OTHER_PDF), force=True)
    assert (tmp_path / "volvo-2025-en.pdf").read_bytes() == PDF
    assert files_in(tmp_path) == ["volvo-2025-en.pdf"]


def test_html_instead_of_pdf_is_rejected(tmp_path):
    client = serving(b"<html>Access denied</html>", content_type="text/html")
    with pytest.raises(DownloadError, match=r"did not return a PDF \(content-type text/html\)"):
        download_report(make_report(), tmp_path, client)
    assert files_in(tmp_path) == []


def test_http_error_names_the_report(tmp_path):
    with pytest.raises(DownloadError, match="volvo-2025-en: HTTP 403"):
        download_report(make_report(), tmp_path, serving(status=403))
    assert files_in(tmp_path) == []


def test_empty_response_is_rejected(tmp_path):
    with pytest.raises(DownloadError, match="empty response"):
        download_report(make_report(), tmp_path, serving(b""))


def test_one_failing_report_does_not_stop_the_others(tmp_path):
    def handler(request):
        if "sandvik" in str(request.url):
            return httpx.Response(404)
        return httpx.Response(200, content=PDF)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    reports = [make_report("sandvik"), make_report("volvo")]
    outcomes = list(download_reports(reports, tmp_path / "raw", client))
    assert isinstance(outcomes[0], DownloadError)
    assert isinstance(outcomes[1], Result)
    assert files_in(tmp_path / "raw") == ["volvo-2025-en.pdf"]
