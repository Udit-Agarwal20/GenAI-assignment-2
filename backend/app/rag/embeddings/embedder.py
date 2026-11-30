"""Embedding adapters with task-aware, bounded in-memory caching."""
import asyncio
import hashlib
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache

import httpx
import numpy as np
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_random_exponential

from app.core.config import settings
from app.rag.embeddings import cache


@dataclass
class EmbeddingResult:
    vectors: list[list[float]]
    model_id: str
    dimensions: int
    calls: int


class RetryableEmbeddingError(Exception):
    pass


class Embedder:
    def __init__(self, provider, model, revision):
        self.provider = provider
        self.model_name = model
        self.revision = revision
        encoding_policy = "window-v1" if provider == "local" else "unit"
        self.identity = f"{provider}:{model}:{revision or 'default'}:{encoding_policy}"
        self._model = None
        self._cache = OrderedDict()
        self._lock = asyncio.Lock()

    def _local_batch(self, texts):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, revision=self.revision or None,
                                              trust_remote_code=False)
        module = self._model
        tokenizer = module.tokenizer
        if not getattr(tokenizer, "is_fast", False):
            return module.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        max_piece = max(16, module.max_seq_length - tokenizer.num_special_tokens_to_add())
        offsets = tokenizer(texts, add_special_tokens=False, return_offsets_mapping=True,
                            truncation=False, verbose=False)["offset_mapping"]
        pieces, groups = [], []
        for text, spans in zip(texts, offsets):
            first = len(pieces)
            weights = []
            for start in range(0, len(spans), max_piece):
                window = spans[start:start + max_piece]
                pieces.append(text[window[0][0]:window[-1][1]])
                weights.append(len(window))
            if not weights:
                pieces.append(text)
                weights.append(1)
            groups.append((first, len(pieces), weights))
        vectors = module.encode(pieces, normalize_embeddings=True, show_progress_bar=False)
        return [np.average(vectors[a:b], axis=0, weights=weights) for a, b, weights in groups]

    async def _gemini_batch(self, texts, task):
        if not settings.google_api_key:
            raise RuntimeError("Gemini embeddings require GOOGLE_API_KEY.")
        model = "models/" + self.model_name.removeprefix("models/")
        body = {"requests": [{"model": model, "content": {"parts": [{"text": t}]},
                              "taskType": task} for t in texts]}
        async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(3), wait=wait_random_exponential(multiplier=1, max=8),
                retry=retry_if_exception_type((httpx.TransportError, RetryableEmbeddingError)), reraise=True,
            ):
                with attempt:
                    response = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/{model}:batchEmbedContents",
                        headers={"x-goog-api-key": settings.google_api_key}, json=body,
                    )
                    if response.status_code == 429 or response.status_code >= 500:
                        raise RetryableEmbeddingError()
                    if response.is_error:
                        raise RuntimeError(f"Gemini embedding request failed ({response.status_code}).")
        return [item["values"] for item in response.json()["embeddings"]]

    async def embed_texts(self, texts, task_type="document"):
        if not texts:
            return EmbeddingResult([], self.identity, 0, 0)
        task = {"query": "RETRIEVAL_QUERY", "semantic": "SEMANTIC_SIMILARITY"}.get(task_type, "RETRIEVAL_DOCUMENT")
        if self.provider == "local":
            task = "local"
        keys = [(task, hashlib.sha256(t.encode()).digest()) for t in texts]
        async with self._lock:
            values = {k: self._cache[k] for k in keys if k in self._cache}
            missing = {k: t for k, t in zip(keys, texts) if k not in values}
            persisted = await asyncio.to_thread(cache.fetch, self.identity, list(missing)) if missing else {}
            values.update(persisted)
            self._cache.update(persisted)
            missing = {k: t for k, t in missing.items() if k not in persisted}
            calls = 0
            items = list(missing.items())
            for i in range(0, len(items), 32):
                batch = items[i:i + 32]
                inputs = [t for _, t in batch]
                try:
                    raw = (await asyncio.to_thread(self._local_batch, inputs) if self.provider == "local"
                           else await self._gemini_batch(inputs, task))
                    matrix = np.asarray(raw, dtype=float)
                    norms = np.linalg.norm(matrix, axis=1)
                    if len(matrix) != len(batch) or not np.isfinite(matrix).all() or np.any(norms <= 0):
                        raise ValueError("Invalid embedding vectors")
                except (ImportError, OSError, ValueError, httpx.TransportError, RetryableEmbeddingError) as exc:
                    raise RuntimeError(f"{self.provider.title()} embeddings unavailable. Check model and provider configuration.") from exc
                computed = [(key, vector) for (key, _), vector in zip(batch, (matrix / norms[:, None]).tolist())]
                await asyncio.to_thread(cache.save, self.identity, computed)
                self._cache.update(computed)
                values.update(computed)
                calls += 1
            while len(self._cache) > 4096:
                self._cache.popitem(last=False)
        vectors = [values[k] for k in keys]
        if len({len(v) for v in vectors}) != 1:
            raise RuntimeError("Embedding dimensions changed during processing.")
        return EmbeddingResult(vectors, self.identity, len(vectors[0]), calls)

    async def embed_query(self, text):
        return (await self.embed_texts([text], "query")).vectors[0]


async def clear_embedding_cache():
    await asyncio.to_thread(cache.clear)
    _embedder.cache_clear()


@lru_cache(maxsize=8)
def _embedder(provider, model, revision):
    return Embedder(provider, model, revision)


def get_embedder(provider=None, model=None, revision=None):
    provider = provider or settings.embedding_provider
    if settings.axiom_hosted and provider != "gemini":
        raise ValueError("This hosted build uses Gemini embeddings.")
    if provider not in ("local", "gemini"):
        raise ValueError("Unknown embedding provider.")
    default = settings.gemini_embedding_model if provider == "gemini" else settings.embedding_model
    name = model or default
    if revision is None:
        revision = settings.embedding_revision
        if not revision and provider == "local" and name in ("all-MiniLM-L6-v2", "sentence-transformers/all-MiniLM-L6-v2"):
            revision = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    return _embedder(provider, name, revision)
