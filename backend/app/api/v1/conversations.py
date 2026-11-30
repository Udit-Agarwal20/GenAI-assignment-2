"""Conversations API."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.core.database import get_db
from app.models.conversation import Conversation, Message

router = APIRouter()


class UpdateConversationRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=120)
    index_id: Optional[str] = None


@router.get("")
async def list_conversations(q: str = Query("", max_length=180), limit: int = Query(100, ge=1, le=200),
                             offset: int = Query(0, ge=0), db: AsyncSession = Depends(get_db)):
    stmt = select(Conversation).order_by(Conversation.updated_at.desc()).limit(limit).offset(offset)
    if q.strip():
        term = q.strip()
        match = select(Message.id).where(Message.conversation_id == Conversation.id,
                                         Message.content.icontains(term, autoescape=True)).exists()
        stmt = stmt.where(or_(Conversation.title.icontains(term, autoescape=True), match))
    result = await db.execute(stmt)
    convs = result.scalars().all()
    return [_conv_summary(c) for c in convs]


@router.get("/{conv_id}")
async def get_conversation(conv_id: str, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    result = await db.execute(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at)
    )
    messages = result.scalars().all()
    d = _conv_summary(conv)
    d["messages"] = [_msg_to_dict(m) for m in messages]
    return d


@router.patch("/{conv_id}")
async def update_conversation(conv_id: str, req: UpdateConversationRequest, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    if req.title is not None:
        if not req.title.strip():
            raise HTTPException(422, "Conversation title cannot be blank.")
        conv.title = req.title.strip()
    if req.index_id is not None:
        conv.index_id = req.index_id
    await db.commit()
    return _conv_summary(conv)


@router.delete("/{conv_id}")
async def delete_conversation(conv_id: str, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    await db.delete(conv)
    await db.commit()
    return {"deleted": True, "conversation_id": conv_id}


def _conv_summary(c: Conversation) -> dict:
    return {
        "id": c.id,
        "title": c.title,
        "index_id": c.index_id,
        "document_ids": c.document_ids,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _msg_to_dict(m: Message) -> dict:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "citations": m.citations,
        "retrieval_data": m.retrieval_data,
        "pipeline_trace": m.pipeline_trace,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }

