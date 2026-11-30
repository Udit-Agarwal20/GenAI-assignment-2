"""Qdrant collections with one owning thread for local-client operations."""
import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.core.config import settings


class QdrantStore:
    def __init__(self):
        self._client = None
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qdrant")

    async def run(self, action, *args):
        return await asyncio.get_running_loop().run_in_executor(self._worker, partial(action, *args))

    @property
    def client(self):
        if self._client is None:
            self._client = (QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=15)
                            if settings.qdrant_url else QdrantClient(path=settings.qdrant_path))
        return self._client

    def close(self):
        if self._client is not None:
            self._client.close()
            self._client = None

    def ensure_collection(self, name, dimensions):
        if name not in self.list_collections():
            self.client.create_collection(name, vectors_config=VectorParams(size=dimensions, distance=Distance.COSINE))

    def upsert_chunks(self, name, chunks, vectors):
        points = [PointStruct(id=str(uuid.UUID(hex=payload["chunk_id"])), vector=v, payload=payload)
                  for payload, v in zip(chunks, vectors, strict=True)]
        for i in range(0, len(points), 128):
            self.client.upsert(name, points=points[i:i + 128], wait=True)
        return len(points)

    def search(self, name, vector, top_k, filters=None):
        results = self.client.query_points(name, query=vector, limit=top_k, query_filter=filters,
                                           with_payload=True, with_vectors=True)
        return [{"score": float(v.score), "payload": v.payload, "vector": v.vector} for v in results.points]

    def delete_collection(self, name):
        if name in self.list_collections():
            self.client.delete_collection(name)

    def list_collections(self):
        return [c.name for c in self.client.get_collections().collections]

    def get_all_vectors(self, name, limit=None, with_vectors=True, filters=None):
        rows, offset = [], None
        while limit is None or len(rows) < limit:
            batch, offset = self.client.scroll(
                name, limit=256 if limit is None else min(256, limit - len(rows)),
                offset=offset, with_payload=True, with_vectors=with_vectors, scroll_filter=filters,
            )
            rows.extend({"vector": row.vector, "payload": row.payload} for row in batch)
            if offset is None:
                break
        return rows


qdrant_store = QdrantStore()
