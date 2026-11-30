"""Stream progress and citation-validated answer segments."""
import asyncio
import json
import re
from datetime import datetime, timezone
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.retrieval import ready_indexes
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.models import Conversation, Document, Message, ProcessingStatus
from app.rag.chunking.spans import token_count
from app.rag.citations.validator import CitationValidator
from app.rag.generation.generator import ABSTENTION, get_generator
from app.rag.retrieval.hybrid_retriever import SearchOptions, add_neighbor_candidates, assemble_context, search

router = APIRouter()
validator = CitationValidator()


class ChatRequest(SearchOptions):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    index_id: str | None = None
    index_ids: list[str] = Field(default_factory=list, max_length=8)
    regenerate: bool = False
    adjacent_context: bool = False


def event(kind, **data):
    return f"data: {json.dumps({'type': kind, **data}, default=str)}\n\n"


@router.post("/stream")
async def chat_stream(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    text = req.message.strip()
    if not text:
        raise HTTPException(422, "Enter a question.")
    ids = req.index_ids or ([req.index_id] if req.index_id else [])
    if not ids:
        raise HTTPException(409, "Select an index or build one in the Chunking Lab.")
    indexes = await ready_indexes(db, ids)
    if len({i.embedding_model for i in indexes}) != 1:
        raise HTTPException(422, "Select indexes with compatible embedding models.")
    conv = await db.get(Conversation, req.conversation_id) if req.conversation_id else None
    if req.conversation_id and not conv:
        raise HTTPException(404, "Conversation not found.")
    if conv is None:
        conv = Conversation(title=text[:65])
        db.add(conv)
        await db.flush()
    cid = conv.id
    previous = (await db.scalars(select(Message).where(Message.conversation_id == cid)
                .order_by(Message.created_at.desc()).limit(12))).all()
    history = [m.content for m in reversed(previous) if m.role == "user"][-4:]
    if req.regenerate and (not history or history[-1] != text):
        raise HTTPException(409, "Only the last question can be regenerated.")
    conv.index_id = ids[0]
    conv.document_ids = list({i.document_id for i in indexes})
    document_ids = conv.document_ids
    source_index = indexes[0]
    source = await db.get(Document, source_index.document_id)
    initial_stages = [{**stage, "origin": "source ingestion"} for stage in (source.metadata_ or {}).get("stages", [])] if source else []
    initial_stages += [{**stage, "origin": "primary index build"} for stage in (source_index.manifest or {}).get("stages", [])]
    conv.updated_at = datetime.now(timezone.utc)
    if not req.regenerate:
        db.add(Message(conversation_id=cid, role="user", content=text))
    await db.commit()
    await db.close()

    async def stream():
        started = perf_counter()
        trace = {"query": text, "stages": list(initial_stages)}
        yield event("start", conversation_id=cid)
        try:
            t = perf_counter()
            prior = history[:-1] if req.regenerate else history
            followup = bool(prior and re.search(r"\b(it|they|that|those|them|this|there|what about|how about)\b", text, re.I))
            rewritten = f"{prior[-1]}\nFollow-up: {text}"[:5000] if followup else text
            trace["stages"].append({"name": "query processing", "duration_ms": (perf_counter() - t) * 1000,
                                    "standalone_query": rewritten, "rewrite_method": "prior-question expansion" if followup else "original"})
            yield event("stage", stage="retrieval")
            rows, diagnostics = await search(indexes, rewritten, req)
            trace["stages"].append({"name": "retrieval", **diagnostics})
            if diagnostics["rerank_ms"] is not None:
                trace["stages"].append({"name": "reranking", "duration_ms": diagnostics["rerank_ms"],
                                        "ranks": [{k: r.get(k) for k in ("first_stage_rank", "reranked_position",
                                                                        "reranker_score")} for r in rows]})
            t = perf_counter()
            neighbors = []
            if req.adjacent_context:
                rows, neighbors = await add_neighbor_candidates(indexes, rows, req)
            evidence, used = assemble_context(rows, settings.max_context_tokens, options=req)
            trace["stages"].append({"name": "context assembly", "duration_ms": (perf_counter() - t) * 1000,
                                    "tokens": used, "evidence_count": len(evidence), "neighbor_candidates": neighbors})
            yield event("evidence", chunks=evidence)
            provider = get_generator()
            if not evidence or provider is None:
                answer = ABSTENTION if not evidence and provider else "Generation is disabled. Retrieved evidence is available below."
                trace["stages"].append({"name": "generation", "status": "skipped",
                                        "reason": "provider disabled" if provider is None else "no evidence"})
                validation = {"citations": [], "valid": answer == ABSTENTION, "abstained": answer == ABSTENTION}
            else:
                yield event("stage", stage="generation")
                t = perf_counter()
                parts, length = [], 0
                async with asyncio.timeout(100):
                    async for token in provider.stream(evidence, prior, text):
                        parts.append(token)
                        length += len(token)
                        if length > 20000:
                            raise RuntimeError("Provider exceeded the answer size limit.")
                answer = "".join(parts).strip()
                trace["stages"].append({"name": "generation", "duration_ms": (perf_counter() - t) * 1000,
                                        "provider": provider.identity, "output_reference_tokens": token_count(answer)})
                yield event("stage", stage="citation validation")
                t = perf_counter()
                validation = validator.validate(answer, evidence)
                rejected = not validation["valid"]
                if rejected:
                    answer = ABSTENTION
                    validation = validator.validate(answer, evidence)
                trace["stages"].append({"name": "citation validation", "duration_ms": (perf_counter() - t) * 1000,
                                        "rejected_provider_answer": rejected, "cited_count": validation["cited_count"],
                                        "abstained": validation["abstained"]})
            trace["total_duration_ms"] = round((perf_counter() - started) * 1000, 2)
            async with AsyncSessionLocal() as session:
                if not await session.get(Conversation, cid):
                    yield event("error", content="Conversation was deleted.")
                    return
                existing = set((await session.scalars(select(Document.id).where(Document.id.in_(document_ids),
                                                                         Document.status != ProcessingStatus.DELETING))).all())
                if existing != set(document_ids):
                    yield event("error", content="A source was deleted during the request.")
                    return
                if req.regenerate and previous and previous[0].role == "assistant":
                    old = await session.get(Message, previous[0].id)
                    if old:
                        await session.delete(old)
                session.add(Message(conversation_id=cid, role="assistant", content=answer,
                                    citations=validation["citations"], pipeline_trace=trace,
                                    retrieval_data={"document_ids": document_ids, "chunks": evidence}))
                await session.commit()
            # Release only validated text. Live stage/evidence events arrive earlier.
            for start in range(0, len(answer), 120):
                yield event("chunk", content=answer[start:start + 120])
            yield event("done", citations=validation["citations"], trace=trace)
        except (ValueError, RuntimeError, TimeoutError) as exc:
            content = str(exc) if not isinstance(exc, TimeoutError) else "Generation timed out."
            yield event("error", content=content or "Request could not be completed.")

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
