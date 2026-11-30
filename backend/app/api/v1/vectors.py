"""Shared PCA projection for compatible vector indexes."""
import asyncio

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sklearn.decomposition import PCA
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.retrieval import ready_indexes
from app.core.database import get_db
from app.rag.retrieval.hybrid_retriever import index_embedder, make_filter, SearchOptions
from app.rag.vectorstores.qdrant_store import qdrant_store

router = APIRouter()


def project(rows, query_vector):
    matrix = np.asarray([row["vector"] for row in rows])
    if len(matrix) <= 1 or np.allclose(matrix, matrix[0]):
        return np.zeros((len(matrix), 3)), [0., 0., 0.], [0., 0., 0.] if query_vector is not None else None
    n = min(3, len(matrix), matrix.shape[1])
    pca = PCA(n_components=n, svd_solver="full").fit(matrix)
    coordinates = np.pad(pca.transform(matrix), ((0, 0), (0, 3 - n)))
    target = None if query_vector is None else np.pad(pca.transform([query_vector])[0], (0, 3 - n)).tolist()
    return coordinates, np.pad(pca.explained_variance_ratio_, (0, 3 - n)).tolist(), target


@router.get("/projection")
async def projection(index_id: list[str] = Query(min_length=1, max_length=4),
                     q: str = Query("", max_length=1000), section: str | None = Query(None, max_length=200),
                     limit: int = Query(500, ge=2, le=1500), db: AsyncSession = Depends(get_db)):
    indexes = await ready_indexes(db, index_id)
    if len({(i.embedding_model, i.embedding_dimensions) for i in indexes}) > 1:
        raise HTTPException(422, "Projection requires compatible embedding indexes.")
    rows = []
    filters = make_filter(SearchOptions(section=section))
    per_index = max(1, limit // len(indexes))
    for index in indexes:
        rows.extend(await qdrant_store.run(qdrant_store.get_all_vectors, index.collection_name, per_index, True, filters))
    if not rows:
        return {"points": [], "explained_variance": [], "query": None, "method": "PCA", "sample_limit": limit}
    query_vector = None
    if q.strip():
        query_vector = await index_embedder(indexes[0]).embed_query(q.strip())
    coords, variance, target = await asyncio.to_thread(project, rows, query_vector)
    points = [{**{k: row["payload"][k] for k in ("chunk_id", "index_id", "document_id", "filename",
              "page_start", "section_title", "strategy_id", "original_text")},
              "coordinates": xyz.tolist()} for row, xyz in zip(rows, coords)]
    return {"points": points, "query": target, "explained_variance": variance, "method": "PCA", "sample_limit": limit}
