"""Typed retrieval requests shared by interactive search and chat."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.indexes import find_index
from app.core.database import get_db
from app.rag.retrieval.hybrid_retriever import SearchOptions, search

router = APIRouter()


class SearchRequest(SearchOptions):
    index_ids: list[str] = Field(min_length=1, max_length=8)
    query: str = Field(min_length=1, max_length=4000)


async def ready_indexes(db, ids):
    return [await find_index(db, idx, ready=True) for idx in dict.fromkeys(ids)]


@router.post("/search")
async def search_index(req: SearchRequest, db: AsyncSession = Depends(get_db)):
    indexes = await ready_indexes(db, req.index_ids)
    try:
        rows, diagnostics = await search(indexes, req.query.strip(), req)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"results": rows, "diagnostics": diagnostics}
