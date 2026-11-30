"""Plain text, Markdown, and DOCX loaders."""
from __future__ import annotations
from pathlib import Path

from app.rag.loaders.base import BaseLoader, ExtractedDocument, ExtractedPage
from app.rag.preprocessing.text_processor import TextProcessor


class TextLoader(BaseLoader):
    def __init__(self) -> None:
        self._p = TextProcessor()

    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() in {".txt", ".md", ".markdown"}

    def load(self, path: Path, document_id: str) -> ExtractedDocument:
        raw = path.read_text(encoding="utf-8", errors="strict")
        cleaned = raw
        headings = self._p.detect_headings(cleaned)
        page = ExtractedPage(
            page_number=1,
            raw_text=raw,
            cleaned_text=cleaned,
            char_start=0,
            char_end=len(cleaned),
            headings=headings,
        )
        return ExtractedDocument(
            document_id=document_id,
            filename=path.name,
            pages=[page],
            total_chars=len(cleaned),
            full_text=cleaned,
            page_count=1,
            metadata={"source": str(path)},
        )


class DocxLoader(BaseLoader):
    def __init__(self) -> None:
        self._p = TextProcessor()

    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() == ".docx"

    def load(self, path: Path, document_id: str) -> ExtractedDocument:
        import docx  # python-docx
        doc = docx.Document(str(path))
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        parts = []
        for element in doc.element.body:
            if element.tag.endswith("}p"):
                paragraph = Paragraph(element, doc)
                prefix = ""
                if paragraph.style and paragraph.style.name.startswith("Heading "):
                    level = paragraph.style.name.removeprefix("Heading ")
                    if level.isdigit():
                        prefix = "#" * min(int(level), 6) + " "
                if paragraph.text.strip():
                    parts.append(prefix + paragraph.text)
            elif element.tag.endswith("}tbl"):
                table = Table(element, doc)
                parts.append("\n".join(" | ".join(cell.text for cell in row.cells) for row in table.rows))
        raw = "\n\n".join(parts)
        cleaned = raw
        headings = self._p.detect_headings(cleaned)
        page = ExtractedPage(
            page_number=1,
            raw_text=raw,
            cleaned_text=cleaned,
            char_start=0,
            char_end=len(cleaned),
            headings=headings,
        )
        return ExtractedDocument(
            document_id=document_id,
            filename=path.name,
            pages=[page],
            total_chars=len(cleaned),
            full_text=cleaned,
            page_count=1,
            metadata={"source": str(path)},
        )

