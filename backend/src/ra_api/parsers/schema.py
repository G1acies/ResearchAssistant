from typing import Any, Literal

from pydantic import BaseModel, Field

BlockType = Literal[
    "heading",
    "paragraph",
    "list",
    "table",
    "code",
    "caption",
    "reference",
    "author",
    "affiliation",
    "formula",
    "header",
    "footer",
    "other",
]


class PageInfo(BaseModel):
    index: int
    label: str
    width: float
    height: float
    text_length: int
    warnings: list[str] = Field(default_factory=list)


class Block(BaseModel):
    id: str
    type: BlockType
    level: int | None = None
    text: str
    markdown: str
    page_start: int
    page_end: int
    bbox: list[float] | None = None
    section_path: list[str] = Field(default_factory=list)
    parent_id: str | None = None
    ord: int


class Section(BaseModel):
    id: str
    title: str
    level: int
    page_start: int
    page_end: int
    kind: str = "body"
    block_ids: list[str] = Field(default_factory=list)


class ParserInfo(BaseModel):
    name: str
    version: str
    options: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int = 0


class SourceInfo(BaseModel):
    pdf_sha256: str
    page_count: int
    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None


class ParseDocument(BaseModel):
    schema_version: int = 1
    parser: ParserInfo
    source: SourceInfo
    pages: list[PageInfo]
    blocks: list[Block]
    sections: list[Section]
    warnings: list[str] = Field(default_factory=list)
