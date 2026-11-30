"""Document extraction workers."""
import asyncio
from time import perf_counter
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.models import Document, Index, ProcessingStatus
from app.rag.loaders.registry import load_document
from app.workers.queue import progress


async def process_document(db, job, document_id):
    doc = await db.get(Document, document_id)
    doc.status = ProcessingStatus.PROCESSING
    await progress(db, job, 1, 2, "Extracting source")
    started = perf_counter()
    extracted = await asyncio.to_thread(load_document, Path(doc.file_path), document_id)
    extraction_ms = (perf_counter() - started) * 1000
    started = perf_counter()
    if not extracted.full_text.strip():
        raise ValueError("No readable text found. Enable OCR for scanned PDFs.")
    if len(extracted.full_text) > settings.max_document_chars:
        raise ValueError("Extracted text exceeds workspace limit.")
    word_count = len(extracted.full_text.split())
    if doc.extracted_text and doc.extracted_text != extracted.full_text:
        ready = await db.scalars(select(Index).where(Index.document_id == doc.id, Index.status == "ready"))
        for index in ready:
            index.status = "stale"
            index.error_message = "The source transcript changed. Rebuild this index."
    doc.extracted_text = extracted.full_text
    doc.metadata_ = {
        "page_map": [[p.char_start, p.char_end, p.page_number] for p in extracted.pages],
        "headings": [heading for p in extracted.pages for heading in p.headings],
        "ocr_pages": [p.page_number for p in extracted.pages if p.metadata.get("ocr")],
        "tables": [{"page": p.page_number, **table} for p in extracted.pages for table in p.metadata.get("tables", [])],
        "stages": [
            {"name": "extraction", "duration_ms": round(extraction_ms, 2), "pages": extracted.page_count},
            {"name": "preprocessing", "duration_ms": round((perf_counter() - started) * 1000, 2),
             "reference": "Assemble page map and extraction metadata", "characters": extracted.total_chars},
        ],
    }
    doc.page_count = extracted.page_count
    doc.char_count = extracted.total_chars
    await progress(db, job, 2, 2, "Source extracted")
    doc.word_count = word_count
    doc.status = ProcessingStatus.COMPLETED
    doc.error_message = None
    return {"page_count": doc.page_count, "character_count": doc.char_count}
