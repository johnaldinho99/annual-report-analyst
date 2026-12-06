import pytest
from pydantic import ValidationError

from analyst.models import (
    Answer,
    Chunk,
    ChunkKind,
    Citation,
    Page,
    ReportRef,
    Verification,
)


def make_report(**overrides) -> ReportRef:
    data = {
        "company_id": "atlas-copco",
        "company": "Atlas Copco",
        "fiscal_year": 2025,
        "url": "https://example.com/annual-report-2025.pdf",
    }
    return ReportRef(**(data | overrides))


def make_citation() -> Citation:
    return Citation(
        chunk_id="volvo-2025-en:p112:0",
        doc_id="volvo-2025-en",
        page=112,
        title="Volvo Annual Report 2025",
        cited_text="Provisions for expected credit losses amounted to ...",
    )


def test_report_doc_id_and_title():
    report = make_report()
    assert report.doc_id == "atlas-copco-2025-en"
    assert report.model_dump()["doc_id"] == "atlas-copco-2025-en"
    assert report.title == "Atlas Copco Annual Report 2025"


@pytest.mark.parametrize("company_id", ["Atlas Copco", "atlas_copco", "-volvo", "skf-", ""])
def test_report_rejects_company_id_that_is_not_a_slug(company_id):
    with pytest.raises(ValidationError):
        make_report(company_id=company_id)


def test_report_rejects_malformed_checksum():
    with pytest.raises(ValidationError):
        make_report(sha256="not-a-sha256")


def test_pages_are_one_based():
    with pytest.raises(ValidationError):
        Page(doc_id="volvo-2025-en", page=0, text="")


def test_chunk_id_is_derived_from_position():
    chunk = Chunk(doc_id="seb-2025-en", page=112, ordinal=3, kind=ChunkKind.TABLE, text="...")
    assert chunk.chunk_id == "seb-2025-en:p112:3"
    assert chunk.model_dump()["chunk_id"] == "seb-2025-en:p112:3"


def test_chunk_text_cannot_be_empty():
    with pytest.raises(ValidationError):
        Chunk(doc_id="seb-2025-en", page=1, ordinal=0, text="")


def test_citation_label_names_report_and_page():
    assert make_citation().label == "Volvo Annual Report 2025, p. 112"


@pytest.mark.parametrize(
    ("verification", "passed"),
    [
        (Verification(), True),
        (Verification(unsupported_numbers=["14.3"]), False),
        (Verification(uncited=True), False),
    ],
)
def test_verification_passes_only_without_findings(verification, passed):
    assert verification.passed is passed


def test_answer_round_trips_through_json():
    answer = Answer(
        question="How does Volvo justify its credit loss provisions in 2025?",
        text="Volvo bases the provisions on ...",
        citations=[make_citation()],
        verification=Verification(),
        model="claude-opus-5-5",
        input_tokens=5200,
        output_tokens=310,
        latency_s=4.2,
    )
    assert Answer.model_validate_json(answer.model_dump_json()) == answer
