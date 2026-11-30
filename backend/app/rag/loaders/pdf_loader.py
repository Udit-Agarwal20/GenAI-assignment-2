"""Extract PDF pages and retain stable source offsets and page metadata."""
import re
from collections import Counter
from pathlib import Path

import fitz

from app.core.config import settings
from app.rag.loaders.base import BaseLoader, ExtractedDocument, ExtractedPage
from app.rag.preprocessing.text_processor import TextProcessor


class PDFLoader(BaseLoader):
    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() == ".pdf"

    def load(self, path: Path, document_id: str) -> ExtractedDocument:
        processor = TextProcessor()
        records = []
        with fitz.open(path) as pdf:
            if pdf.needs_pass or len(pdf) > settings.max_pdf_pages:
                raise ValueError("Encrypted PDF or page limit exceeded.")
            total = 0
            for page in pdf:
                raw = page.get_text()
                ocr = False
                if not raw.strip() and settings.ocr_enabled:
                    raw = page.get_text(textpage=page.get_textpage_ocr(dpi=150, full=True))
                    ocr = True
                tables = []
                if not ocr and page.number < 100 and page.get_drawings():
                    try:
                        tables = [{"rows": t.row_count, "columns": t.col_count, "bounds": list(t.bbox)}
                                  for t in page.find_tables().tables][:30]
                    except (ValueError, RuntimeError, IndexError):
                        # Keep the source transcript available when heuristic table detection fails.
                        pass
                records.append((raw, ocr, tables))
                total += len(raw)
                if total > settings.max_document_chars:
                    raise ValueError("Extracted text exceeds workspace limit.")

        def footer_key(line):
            return re.sub(r"\d+", "#", line.strip())

        edge_lines = Counter(key for raw, _, _ in records for key in {
            footer_key(line) for line in raw.splitlines()[-3:] if line.strip() and len(line) <= 110
        })
        repeating = {k for k, n in edge_lines.items() if n >= max(3, len(records) * 0.6)}
        pages = []
        offset = 0
        for index, (raw, ocr, tables) in enumerate(records, 1):
            lines = raw.splitlines()
            tail = [line for line in lines[-3:] if footer_key(line) not in repeating]
            source = "\n".join(lines[:-3] + tail)
            pages.append(ExtractedPage(index, raw, source, offset, offset + len(source),
                                       processor.detect_headings(source), {"ocr": ocr, "tables": tables}))
            offset += len(source) + 1
        text = "\n".join(p.cleaned_text for p in pages)
        return ExtractedDocument(document_id, path.name, pages, len(text), text, len(pages))
