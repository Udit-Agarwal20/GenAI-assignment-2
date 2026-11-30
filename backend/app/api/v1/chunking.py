"""Chunk previews use exactly the same pipeline as index construction."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.document import Document, ProcessingStatus
from app.rag.chunking.engine import chunk_text, serialize_chunk
from app.rag.chunking.registry import STRATEGY_METADATA

router = APIRouter()


class Source(BaseModel):
    text: str | None = Field(None, max_length=100_000)
    document_id: str | None = None


class PreviewRequest(Source):
    strategy_id: str
    params: dict = Field(default_factory=dict)


class CompareRequest(Source):
    strategy_ids: list[str] = Field(min_length=2, max_length=4)
    params: dict[str, dict] = Field(default_factory=dict)


async def resolve_source(req, db):
    if req.document_id:
        doc = await db.get(Document, req.document_id)
        if not doc or not doc.extracted_text or doc.status == ProcessingStatus.DELETING:
            raise HTTPException(404, "Processed document required.")
        return doc.extracted_text, doc.id, (doc.metadata_ or {}).get("page_map", []), doc.sha256_hash
    if req.text is None:
        raise HTTPException(422, "Provide sample text or a document.")
    from hashlib import sha256
    version = sha256(req.text.encode()).hexdigest()
    return req.text, "preview", [(0, len(req.text), 1)], version


async def preview(source, strategy, params):
    text, doc, pages, version = source
    try:
        chunks, metrics = await chunk_text(text, doc, strategy, params, pages, version)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"strategy_id": strategy, "source_text": text, "chunks": [serialize_chunk(c) for c in chunks],
            "metrics": metrics}


@router.get("/strategies")
async def list_strategies():
    return list(STRATEGY_METADATA.values())


@router.post("/preview")
async def preview_chunks(req: PreviewRequest, db: AsyncSession = Depends(get_db)):
    return await preview(await resolve_source(req, db), req.strategy_id, req.params)


@router.post("/compare")
async def compare_chunks(req: CompareRequest, db: AsyncSession = Depends(get_db)):
    source = await resolve_source(req, db)
    if len(set(req.strategy_ids)) != len(req.strategy_ids):
        raise HTTPException(422, "Select distinct strategies.")
    return {sid: await preview(source, sid, req.params.get(sid, {})) for sid in req.strategy_ids}
