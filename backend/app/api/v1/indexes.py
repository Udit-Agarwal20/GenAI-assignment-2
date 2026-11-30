"""Build and manage isolated vector indexes."""
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models import Document, Index, Job
from app.rag.chunking.base import ChunkResult
from app.rag.chunking.engine import chunk_text, serialize_chunk
from app.rag.chunking.registry import STRATEGY_METADATA, validate_config
from app.rag.embeddings.embedder import get_embedder
from app.rag.vectorstores.qdrant_store import qdrant_store
from app.workers.queue import ACTIVE, progress, schedule

router = APIRouter()


class CreateIndexRequest(BaseModel):
    document_id: str
    strategy_id: str
    params: dict = Field(default_factory=dict)
    name: str | None = Field(None, max_length=150)
    embedding_provider: str | None = None
    embedding_model: str | None = Field(None, max_length=180)


def index_data(i):
    return {k: getattr(i, k) for k in (
        "id", "name", "document_id", "strategy_id", "strategy_config", "configuration_hash",
        "embedding_model", "embedding_dimensions", "chunk_count", "status", "error_message",
        "created_at", "updated_at", "index_size_bytes", "manifest",
    )}


async def find_index(db, index_id, ready=False):
    idx = await db.get(Index, index_id)
    if not idx:
        raise HTTPException(404, "Index not found.")
    if ready and idx.status != "ready":
        raise HTTPException(409, "Index must be ready.")
    return idx


@router.get("")
async def list_indexes(limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
                       db: AsyncSession = Depends(get_db)):
    return [index_data(i) for i in (await db.scalars(
        select(Index).order_by(Index.created_at.desc()).limit(limit).offset(offset)
    )).all()]


@router.post("", status_code=202)
async def create_index(req: CreateIndexRequest, db: AsyncSession = Depends(get_db)):
    doc = await db.get(Document, req.document_id)
    if not doc or not doc.extracted_text or doc.status.value != "completed":
        raise HTTPException(409, "A processed document is required.")
    try:
        config = validate_config(req.strategy_id, req.params)
        embedder = get_embedder(req.embedding_provider, req.embedding_model)
        metadata = STRATEGY_METADATA[req.strategy_id]
        if embedder.provider == "gemini" and not settings.google_api_key:
            raise ValueError("Gemini embeddings require GOOGLE_API_KEY.")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    fingerprint = {"document": doc.id, "version": doc.sha256_hash, "strategy": req.strategy_id,
                   "strategy_version": "2.0", "config": config, "embedding": embedder.identity}
    if metadata["requires_embedding"]:
        fingerprint["boundary_model"] = get_embedder(model=config.get("semantic_model")).identity
    if metadata["requires_llm"]:
        from app.rag.generation.generator import get_generator
        provider = get_generator()
        fingerprint["proposition_model"] = provider.identity if provider else "deterministic"
    config_hash = ChunkResult.make_config_hash(fingerprint)
    collection = f"axiom_{doc.id.replace('-', '')}_{config_hash}"
    idx = await db.scalar(select(Index).where(Index.collection_name == collection))
    if idx and idx.status in (*ACTIVE, "ready", "deleting"):
        raise HTTPException(409, {"message": "This configuration already has an index.", "index_id": idx.id})
    if not idx:
        idx = Index(name=req.name or f"{doc.filename} · {metadata['name']}", document_id=doc.id,
                    strategy_id=req.strategy_id, strategy_config=config, configuration_hash=config_hash,
                    embedding_model=embedder.identity, collection_name=collection)
        db.add(idx)
        try:
            await db.flush()
        except IntegrityError:
            raise HTTPException(409, "This configuration already has an index.") from None
    idx.error_message = None
    idx.status = "pending"
    idx.manifest = {**fingerprint, "embedding_provider": embedder.provider,
                    "embedding_model": embedder.model_name, "revision": embedder.revision}
    job = Job(type="index", document_id=doc.id, progress={"index_id": idx.id, "message": "Queued"})
    db.add(job)
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(409, "This configuration already has an index.") from None
    schedule(job.id, build_index, idx.id)
    return {"index": index_data(idx), "job_id": job.id}


@router.get("/{index_id}")
async def get_index(index_id: str, db: AsyncSession = Depends(get_db)):
    return index_data(await find_index(db, index_id))


@router.delete("/{index_id}")
async def delete_index(index_id: str, db: AsyncSession = Depends(get_db)):
    index = await find_index(db, index_id)
    if index.status in ACTIVE:
        raise HTTPException(409, "Wait for active indexing before deleting the index.")
    active = await db.scalar(select(Job.id).where(Job.type == "evaluate", Job.document_id == index.document_id,
                                                   Job.status.in_(ACTIVE)).limit(1))
    if active:
        raise HTTPException(409, "Wait for active benchmark jobs before deleting this index.")
    index.status = "deleting"
    await db.commit()
    try:
        await qdrant_store.run(qdrant_store.delete_collection, index.collection_name)
    except Exception:
        index.error_message = "Index deletion was interrupted. Retry the operation."
        await db.commit()
        raise HTTPException(503, index.error_message) from None
    await db.delete(index)
    await db.commit()
    return {"deleted": True, "index_id": index_id}


async def build_index(db, job, index_id):
    index = await db.get(Index, index_id)
    doc = await db.get(Document, index.document_id)
    manifest = index.manifest
    embedder = get_embedder(manifest["embedding_provider"], manifest["embedding_model"], manifest["revision"])
    index.status = "running"
    started = time.perf_counter()
    await progress(db, job, 0, 3, "Chunking")
    chunks, statistics = await chunk_text(doc.extracted_text, doc.id, index.strategy_id, index.strategy_config,
                                          (doc.metadata_ or {}).get("page_map", []), doc.sha256_hash)
    parents = {c.chunk_id: serialize_chunk(c) for c in chunks if c.metadata["is_parent"]}
    children = [c for c in chunks if not c.metadata["is_parent"]]
    if not children or len(children) > 12000:
        raise ValueError("Index requires between 1 and 12,000 searchable chunks.")
    await progress(db, job, 1, 3, f"Embedding {len(children)} chunks")
    vectors, payloads = [], []
    embed_start = time.perf_counter()
    calls = 0
    for offset in range(0, len(children), 64):
        group = children[offset:offset + 64]
        embedded = await embedder.embed_texts([
            f"{c.section_title or ''}\n{c.metadata.get('proposition') or c.normalized_text}" for c in group
        ])
        calls += embedded.calls
        vectors.extend(embedded.vectors)
        for chunk in group:
            chunk.index_id, chunk.embedding_model_id = index_id, embedder.identity
            context = parents.get(chunk.parent_chunk_id)
            if context:
                context = {**context, "index_id": index_id, "embedding_model_id": embedder.identity,
                           "filename": doc.filename, "collection": doc.collection}
                # Extremely large parents remain reconstructible using recorded offsets.
                if context["character_count"] > 16_000:
                    context = None
            payloads.append({**serialize_chunk(chunk), "filename": doc.filename,
                             "collection": doc.collection, "parent": context})
        await progress(db, job, 1, 3, f"Embedded {len(vectors)} / {len(children)}")
    embedding_ms = (time.perf_counter() - embed_start) * 1000
    await progress(db, job, 2, 3, "Writing vector index")
    collection = index.collection_name
    write_started = time.perf_counter()
    try:
        await qdrant_store.run(qdrant_store.delete_collection, collection)
        await qdrant_store.run(qdrant_store.ensure_collection, collection, len(vectors[0]))
        count = await qdrant_store.run(qdrant_store.upsert_chunks, collection, payloads, vectors)
        await progress(db, job, 3, 3, "Index ready")
    except Exception:
        await qdrant_store.run(qdrant_store.delete_collection, collection)
        raise
    path = Path(settings.qdrant_path) / "collection" / collection
    index.index_size_bytes = sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.exists() else None
    index.chunk_count = count
    index.embedding_dimensions = len(vectors[0])
    index.manifest = {**manifest, "dimensions": index.embedding_dimensions,
                      "stages": [
                          {"name": "chunking", "duration_ms": statistics["processing_time_ms"],
                           "chunks": count, "strategy": index.strategy_id, "configuration": index.configuration_hash},
                          {"name": "embedding", "duration_ms": round(embedding_ms, 2),
                           "calls": calls, "model": embedder.identity, "dimensions": index.embedding_dimensions},
                          {"name": "vector indexing", "duration_ms": round((time.perf_counter() - write_started) * 1000, 2),
                           "stored_vectors": count, "index_size_bytes": index.index_size_bytes},
                      ], "metrics": {
        **statistics, "embedding_ms": round(embedding_ms, 2), "embedding_calls": calls,
        "build_ms": round((time.perf_counter() - started) * 1000, 2),
    }}
    index.status = "ready"
    return {"chunk_count": count, "dimensions": index.embedding_dimensions}
