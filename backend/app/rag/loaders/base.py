"""Base loader interface and extracted document structures."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ExtractedPage:
    page_number: int
    raw_text: str
    cleaned_text: str
    char_start: int = 0
    char_end: int = 0
    headings: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


@dataclass
class ExtractedDocument:
    document_id: str
    filename: str
    pages: list[ExtractedPage]
    total_chars: int
    full_text: str
    page_count: int
    metadata: dict = field(default_factory=dict)


class BaseLoader:
    def can_load(self, path: Path) -> bool:
        raise NotImplementedError

    def load(self, path: Path, document_id: str) -> ExtractedDocument:
        raise NotImplementedError

