"""Credential-free configuration and persisted retrieval preferences."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.models import Preferences
from app.rag.generation.generator import get_generator

router = APIRouter()
KEY = "retrieval"


class RetrievalPreferences(BaseModel):
    max_context_tokens: int = Field(ge=256, le=16000)
    default_retrieval_k: int = Field(ge=1, le=40)


def apply_preferences(values):
    for key, value in RetrievalPreferences.model_validate(values).model_dump().items():
        setattr(settings, key, value)


async def load_preferences():
    async with AsyncSessionLocal() as db:
        entry = await db.get(Preferences, KEY)
        if entry:
            apply_preferences(entry.values)


@router.get("")
async def read_settings():
    provider = get_generator()
    remote_vectors = bool(settings.qdrant_url and not settings.qdrant_url.startswith(
        ("http://127.0.0.1:", "http://localhost:", "http://qdrant:")
    ))
    remote_generation = bool(provider and provider.provider == "ollama" and not settings.ollama_base_url.startswith(
        ("http://127.0.0.1:", "http://localhost:", "http://host.docker.internal:")
    ))
    return {"mode": "single-user", "llm_provider": settings.llm_provider,
            "generation_enabled": provider is not None, "generation_model": provider.model if provider else None,
            "embedding_provider": settings.embedding_provider,
            "embedding_model": settings.gemini_embedding_model if settings.embedding_provider == "gemini" else settings.embedding_model,
            "reranker_model": settings.reranker_model, "max_upload_size_mb": settings.max_upload_size_mb,
            "max_context_tokens": settings.max_context_tokens, "default_retrieval_k": settings.default_retrieval_k,
            "qdrant_mode": "server" if settings.qdrant_url else "local", "ocr_enabled": settings.ocr_enabled,
            "external_document_processing": settings.embedding_provider == "gemini" or remote_vectors or remote_generation or
                                            bool(provider and provider.provider == "gemini")}


@router.patch("")
async def update_settings(req: RetrievalPreferences, db: AsyncSession = Depends(get_db)):
    values = req.model_dump()
    await db.merge(Preferences(id=KEY, values=values))
    await db.commit()
    apply_preferences(values)
    return await read_settings()
