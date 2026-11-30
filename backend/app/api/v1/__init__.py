"""API v1 router aggregator."""
from fastapi import APIRouter

from app.api.v1.documents import router as documents_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.chunking import router as chunking_router
from app.api.v1.indexes import router as indexes_router
from app.api.v1.chat import router as chat_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.vectors import router as vectors_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.evaluations import router as evaluations_router
from app.api.v1.settings_api import router as settings_router

from app.api.v1.retrieval import router as retrieval_router

router = APIRouter()
router.include_router(retrieval_router, prefix="/retrieval", tags=["Retrieval"])
router.include_router(documents_router, prefix="/documents", tags=["Documents"])
router.include_router(jobs_router, prefix="/jobs", tags=["Jobs"])
router.include_router(chunking_router, prefix="/chunking", tags=["Chunking"])
router.include_router(indexes_router, prefix="/indexes", tags=["Indexes"])
router.include_router(chat_router, prefix="/chat", tags=["Chat"])
router.include_router(conversations_router, prefix="/conversations", tags=["Conversations"])
router.include_router(vectors_router, prefix="/vectors", tags=["Vectors"])
router.include_router(analytics_router, prefix="/analytics", tags=["Analytics"])
router.include_router(evaluations_router, prefix="/evaluations", tags=["Evaluations"])
router.include_router(settings_router, prefix="/settings", tags=["Settings"])

