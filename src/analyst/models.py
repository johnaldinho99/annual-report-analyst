"""Data contracts between the pipeline stages.

    download -> parse -> chunk -> index -> retrieve -> answer -> verify

ReportRef       one annual report in the manifest
Page            text and transcribed tables of one PDF page
Chunk           a retrievable passage; never spans pages, so citations stay page-exact
RetrievedChunk  a chunk with its rank in each retriever and its final score
Citation        a passage the answer relies on, resolved to its page
Verification    deterministic checks on an answer (no LLM involved)
Answer          the generated answer with citations, verification and usage data

Page numbers are 1-based PDF page indices. That is what PDF viewers and
`report.pdf#page=N` links use. Printed page labels often differ in annual
reports and are kept separately when the PDF defines them.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, computed_field

SLUG = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
SHA256 = r"^[0-9a-f]{64}$"


class ReportRef(BaseModel):
    """One annual report, as listed in the report manifest."""

    company_id: str = Field(pattern=SLUG, examples=["atlas-copco"])
    company: str = Field(min_length=1, examples=["Atlas Copco"])
    fiscal_year: int = Field(ge=2000, le=2100, description="Year in which the fiscal year ends.")
    language: Literal["en", "sv"] = "en"
    url: HttpUrl
    sha256: str | None = Field(
        default=None, pattern=SHA256, description="Pinned on first download."
    )

    @computed_field
    @property
    def doc_id(self) -> str:
        return f"{self.company_id}-{self.fiscal_year}-{self.language}"

    @property
    def title(self) -> str:
        return f"{self.company} Annual Report {self.fiscal_year}"


class Page(BaseModel):
    """Extracted content of one PDF page."""

    doc_id: str
    page: int = Field(ge=1)
    label: str | None = Field(default=None, description="Printed page label, if the PDF has one.")
    text: str
    tables_md: list[str] = Field(default_factory=list)


class ChunkKind(StrEnum):
    TEXT = "text"
    TABLE = "table"


class Chunk(BaseModel):
    """A retrievable passage within a single page."""

    doc_id: str
    page: int = Field(ge=1)
    ordinal: int = Field(ge=0, description="Position of the chunk within its page.")
    kind: ChunkKind = ChunkKind.TEXT
    section: str | None = Field(
        default=None, description="Nearest heading, for the context header."
    )
    text: str = Field(min_length=1)

    @computed_field
    @property
    def chunk_id(self) -> str:
        return f"{self.doc_id}:p{self.page}:{self.ordinal}"


class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float
    ranks: dict[str, int] = Field(
        default_factory=dict,
        description='1-based rank per retriever, e.g. {"bm25": 3, "dense": 1}.',
    )


class Citation(BaseModel):
    chunk_id: str
    doc_id: str
    page: int = Field(ge=1)
    title: str = Field(description='Report title, e.g. "Volvo Annual Report 2025".')
    cited_text: str

    @property
    def label(self) -> str:
        return f"{self.title}, p. {self.page}"


class Verification(BaseModel):
    unsupported_numbers: list[str] = Field(
        default_factory=list, description="Numbers in the answer not found in any cited passage."
    )
    uncited: bool = Field(default=False, description="Answered without citing anything.")

    @property
    def passed(self) -> bool:
        return not self.unsupported_numbers and not self.uncited


class Answer(BaseModel):
    question: str
    text: str
    citations: list[Citation] = Field(default_factory=list)
    abstained: bool = Field(default=False, description="True when the reports lack the answer.")
    verification: Verification | None = None
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
