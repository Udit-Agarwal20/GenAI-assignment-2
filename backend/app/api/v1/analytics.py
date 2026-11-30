"""Real workspace totals and recent query traces."""
from statistics import median

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.conversations import _conv_summary
from app.api.v1.jobs import job_data
from app.core.database import get_db
from app.models import Conversation, Document, EvaluationRun, Index, Job, Message
from app.rag.chunking.registry import STRATEGY_METADATA

router = APIRouter()


@router.get("")
async def analytics(db: AsyncSession = Depends(get_db)):
    indexes = (await db.scalars(select(Index).where(Index.status == "ready"))).all()
    recent = (await db.scalars(select(Message).where(Message.role == "assistant")
              .order_by(desc(Message.created_at)).limit(40))).all()
    latencies = [s["duration_ms"] for m in recent for s in (m.pipeline_trace or {}).get("stages", [])
                 if s["name"] == "retrieval" and "duration_ms" in s]
    runs = (await db.scalars(select(EvaluationRun).order_by(desc(EvaluationRun.created_at)).limit(6))).all()
    jobs = (await db.scalars(select(Job).order_by(desc(Job.created_at)).limit(8))).all()
    conversations = (await db.scalars(select(Conversation).order_by(desc(Conversation.updated_at)).limit(6))).all()
    return {
        "document_count": await db.scalar(select(func.count(Document.id))),
        "indexed_documents": len({i.document_id for i in indexes}), "ready_indexes": len(indexes),
        "total_chunks": sum(i.chunk_count or 0 for i in indexes), "strategies": len(STRATEGY_METADATA),
        "query_count": await db.scalar(select(func.count(Message.id)).where(Message.role == "user")),
        "median_retrieval_ms": median(latencies) if latencies else None,
        "storage_bytes": sum(i.index_size_bytes or 0 for i in indexes),
        "jobs": [job_data(j) for j in jobs], "conversations": [_conv_summary(c) for c in conversations],
        "evaluations": [{"id": r.id, "name": r.name, "status": r.status} for r in runs],
        "traces": [{"id": m.id, "conversation_id": m.conversation_id, **m.pipeline_trace}
                   for m in recent if m.pipeline_trace],
    }
