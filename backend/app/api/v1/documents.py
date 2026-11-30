"""Private workspace document lifecycle and page-level source links."""
import asyncio
import io
import uuid
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models import Conversation, Document, EvaluationRun, Index, Job, Message, ProcessingStatus
from app.rag.embeddings.embedder import clear_embedding_cache
from app.rag.loaders.registry import SUPPORTED_EXTENSIONS
from app.rag.vectorstores.qdrant_store import qdrant_store
from app.utils.helpers import sanitize_filename, sha256_bytes
from app.workers.ingestion import process_document
from app.workers.queue import ACTIVE, schedule

router = APIRouter()
MIME = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown",
        ".markdown": "text/markdown", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def validate_file(content, suffix):
    if not content:
        raise ValueError("Empty file.")
    if suffix == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF signature.")
    elif suffix == ".docx":
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if (len(members) > 5000 or sum(m.file_size for m in members) > 80_000_000
                    or "word/document.xml" not in archive.namelist()
                    or "[Content_Types].xml" not in archive.namelist()):
                raise ValueError("Invalid DOCX or archive expansion limit exceeded.")
    elif "\x00" in content.decode("utf-8-sig"):
        raise ValueError("Expected UTF-8 text.")


def document_data(doc):
    return {k: getattr(doc, k) for k in (
        "id", "filename", "file_size", "mime_type", "sha256_hash", "page_count", "char_count",
        "word_count", "status", "error_message", "collection", "created_at", "updated_at",
    )} | {"document_version": doc.sha256_hash}


async def find_document(db, doc_id, *, allow_deleting=False):
    doc = await db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found.")
    if doc.status == ProcessingStatus.DELETING and not allow_deleting:
        raise HTTPException(409, "Document deletion is in progress. Retry deletion if it was interrupted.")
    return doc


@router.get("")
async def list_documents(collection: str | None = None, q: str = "", limit: int = Query(100, ge=1, le=200),
                         offset: int = Query(0, ge=0), db: AsyncSession = Depends(get_db)):
    stmt = select(Document).order_by(Document.created_at.desc()).limit(limit).offset(offset)
    if collection:
        stmt = stmt.where(Document.collection == collection)
    if q:
        stmt = stmt.where(Document.filename.icontains(q[:200], autoescape=True))
    return [document_data(d) for d in (await db.scalars(stmt)).all()]


@router.post("", status_code=202)
async def upload_document(file: UploadFile = File(...), collection: str = Form("default", max_length=80),
                          db: AsyncSession = Depends(get_db)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(415, "Use PDF, TXT, Markdown, or DOCX.")
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    await file.close()
    if len(content) > max_bytes:
        raise HTTPException(413, "Upload exceeds the workspace limit.")
    try:
        await asyncio.to_thread(validate_file, content, suffix)
    except (ValueError, zipfile.BadZipFile):
        raise HTTPException(422, "File contents do not match a supported format.") from None
    digest = sha256_bytes(content)
    existing_id = await db.scalar(select(Document.id).where(Document.sha256_hash == digest))
    if existing_id:
        raise HTTPException(409, {"message": "This document already exists in the workspace.",
                                  "document_id": existing_id})
    doc_id = str(uuid.uuid4())
    name = Path((file.filename or "upload").replace("\\", "/")).name
    filename = (sanitize_filename(Path(name).stem).strip(".") or "document") + suffix
    path = Path(settings.upload_dir) / (doc_id + suffix)
    doc = Document(id=doc_id, filename=filename, original_filename=filename, file_path=str(path),
                   file_size=len(content), mime_type=MIME[suffix], sha256_hash=digest,
                   collection=collection.strip() or "default")
    job = Job(type="ingest", document_id=doc.id)
    try:
        await asyncio.to_thread(path.write_bytes, content)
        db.add_all([doc, job])
        await db.commit()
    except IntegrityError:
        await asyncio.to_thread(path.unlink, missing_ok=True)
        raise HTTPException(409, "This document already exists in the workspace.") from None
    except Exception:
        await asyncio.to_thread(path.unlink, missing_ok=True)
        raise
    schedule(job.id, process_document, doc.id)
    return {"document": document_data(doc), "job_id": job.id}


@router.get("/{doc_id}")
async def get_document(doc_id: str, db: AsyncSession = Depends(get_db)):
    doc = await find_document(db, doc_id)
    indexes = (await db.scalars(select(Index).where(Index.document_id == doc.id))).all()
    return {**document_data(doc), "extracted_text_preview": (doc.extracted_text or "")[:5000],
            "metadata": doc.metadata_, "index_count": len(indexes),
            "chunk_count": sum(i.chunk_count or 0 for i in indexes),
            "embedding_models": sorted({i.embedding_model for i in indexes})}


@router.get("/{doc_id}/pages/{page}")
async def get_page(doc_id: str, page: int, db: AsyncSession = Depends(get_db)):
    doc = await find_document(db, doc_id)
    mapping = (doc.metadata_ or {}).get("page_map", [])
    for start, end, number in mapping:
        if page == number:
            return {"document_id": doc_id, "page": page, "filename": doc.filename,
                    "text": doc.extracted_text[start:end], "is_pdf": doc.mime_type == "application/pdf"}
    raise HTTPException(404, "Source page not found.")


@router.get("/{doc_id}/file")
async def get_file(doc_id: str, db: AsyncSession = Depends(get_db)):
    doc = await find_document(db, doc_id)
    inline = doc.mime_type == "application/pdf"
    return FileResponse(doc.file_path, media_type=doc.mime_type, filename=doc.filename,
                        content_disposition_type="inline" if inline else "attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
                                 "Content-Security-Policy": "sandbox"})


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, db: AsyncSession = Depends(get_db)):
    doc = await find_document(db, doc_id, allow_deleting=True)
    active = await db.scalar(select(Job.id).where(Job.document_id == doc_id, Job.status.in_(ACTIVE)).limit(1))
    if active:
        raise HTTPException(409, "Wait for active processing before deleting the source.")
    indexes = (await db.scalars(select(Index).where(Index.document_id == doc_id))).all()
    if any(i.status in ACTIVE for i in indexes):
        raise HTTPException(409, "Wait for active indexing before deleting the source.")
    doc.status = ProcessingStatus.DELETING
    for index in indexes:
        index.status = "deleting"
    await db.commit()
    index_ids = {index.id for index in indexes}
    try:
        for index in indexes:
            await qdrant_store.run(qdrant_store.delete_collection, index.collection_name)
        await asyncio.to_thread(Path(doc.file_path).unlink, missing_ok=True)
        await clear_embedding_cache()
    except Exception:
        doc.error_message = "Deletion was interrupted. Retry the operation."
        await db.commit()
        raise HTTPException(503, doc.error_message) from None
    for run in (await db.scalars(select(EvaluationRun))).all():
        if (run.config or {}).get("document_id") == doc_id or index_ids.intersection(run.index_ids or []):
            await db.delete(run)
    for conv in (await db.scalars(select(Conversation))).all():
        if doc_id in (conv.document_ids or []):
            conv.document_ids = [item for item in conv.document_ids if item != doc_id]
        if conv.index_id in index_ids:
            conv.index_id = None
    # Any answer derived from this document may quote it in the conversation.
    # Remove the derived assistant turn together with its evidence and trace.
    for message in (await db.scalars(select(Message).where(Message.role == "assistant"))).all():
        data = message.retrieval_data or {}
        if (doc_id in data.get("document_ids", []) or
                any(c.get("document_id") == doc_id for c in data.get("chunks", []))):
            await db.delete(message)
    await db.execute(delete(Document).where(Document.id == doc_id))
    await db.commit()
    return {"deleted": True, "document_id": doc_id}


@router.post("/{doc_id}/process", status_code=202)
async def reprocess_document(doc_id: str, db: AsyncSession = Depends(get_db)):
    doc = await find_document(db, doc_id)
    if await db.scalar(select(Job.id).where(Job.document_id == doc_id, Job.status.in_(ACTIVE)).limit(1)):
        raise HTTPException(409, "This document already has an active job.")
    job = Job(type="ingest", document_id=doc_id)
    doc.status = ProcessingStatus.PENDING
    doc.error_message = None
    db.add(job)
    await db.commit()
    schedule(job.id, process_document, doc_id)
    return {"job_id": job.id}


@router.get("/{doc_id}/pages/{page}/image", responses={200: {"content": {"image/png": {}}}})
async def render_pdf_page(doc_id: str, page: int, db: AsyncSession = Depends(get_db)):
    """Render a bounded raster preview so the viewer need not run a PDF plugin."""
    import fitz
    from fastapi import Response

    doc = await find_document(db, doc_id)
    if doc.mime_type != "application/pdf" or not 1 <= page <= (doc.page_count or 0):
        raise HTTPException(404, "PDF page not found.")

    def render():
        with fitz.open(doc.file_path) as pdf:
            sheet = pdf[page - 1]
            scale = min(2, 1440 / max(sheet.rect.width, sheet.rect.height))
            return sheet.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).tobytes("png")

    return Response(await asyncio.to_thread(render), media_type="image/png")
