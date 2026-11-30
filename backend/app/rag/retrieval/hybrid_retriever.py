"""Dense, lexical, and weighted reciprocal-rank fusion over independent indexes."""
import asyncio
import re
from collections import defaultdict
from functools import lru_cache
from time import perf_counter
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field, model_validator
from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue, Range

from app.core.config import settings
from app.rag.chunking.spans import token_count
from app.rag.embeddings.embedder import get_embedder
from app.rag.retrieval.bm25_retriever import BM25Retriever
from app.rag.vectorstores.qdrant_store import qdrant_store


class SearchOptions(BaseModel):
    retrieval_k: int = Field(default_factory=lambda: settings.default_retrieval_k, ge=1, le=40)
    retrieval_mode: Literal["dense", "lexical", "sparse", "hybrid"] = "hybrid"
    dense_weight: float = Field(0.6, ge=0, le=1)
    rrf_constant: int = Field(60, ge=1, le=100)
    mmr: bool = False
    rerank: bool = False
    multi_query: bool = False
    section: str | None = Field(None, max_length=200)
    collection: str | None = Field(None, max_length=80)
    document_version: str | None = Field(None, max_length=64)
    configuration_hash: str | None = Field(None, max_length=64)
    page_from: int | None = Field(None, ge=1)
    page_to: int | None = Field(None, ge=1)

    @model_validator(mode="after")
    def validate_range(self):
        if self.page_from and self.page_to and self.page_from > self.page_to:
            raise ValueError("Start page must not exceed end page.")
        if self.mmr and self.retrieval_mode in ("lexical", "sparse"):
            raise ValueError("MMR requires dense or hybrid retrieval.")
        return self


def make_filter(options):
    match = {key: getattr(options, key) for key in ("collection", "document_version", "configuration_hash")}
    match["section_title"] = options.section
    conditions = [FieldCondition(key=key, match=MatchValue(value=value)) for key, value in match.items() if value]
    if options.page_from:
        conditions.append(FieldCondition(key="page_end", range=Range(gte=options.page_from)))
    if options.page_to:
        conditions.append(FieldCondition(key="page_start", range=Range(lte=options.page_to)))
    return Filter(must=conditions) if conditions else None


def index_embedder(index):
    manifest = index.manifest or {}
    if "embedding_provider" not in manifest:
        raise ValueError("This older index must be rebuilt.")
    adapter = get_embedder(manifest["embedding_provider"], manifest["embedding_model"], manifest.get("revision", ""))
    if adapter.identity != index.embedding_model:
        raise ValueError("Embedding configuration does not match the index.")
    return adapter


def reciprocal_rank_fusion(rankings, k=60, weights=None):
    scores = defaultdict(float)
    for ranking, weight in zip(rankings, weights or [1.0] * len(rankings)):
        for rank, item in enumerate(dict.fromkeys(ranking), 1):
            scores[item] += weight / (k + rank)
    return dict(scores)


def _lexical(query, rows, limit):
    retriever = BM25Retriever()
    retriever.index([r["payload"] for r in rows])
    return retriever.search(query, limit)


@lru_cache(maxsize=2)
def reranker(model):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(model, trust_remote_code=False)


def _rerank(query, rows):
    if not settings.reranker_model:
        raise ValueError("Configure RERANKER_MODEL to enable reranking.")
    pairs = [(query, row["chunk"]["original_text"]) for row in rows]
    scores = reranker(settings.reranker_model).predict(pairs, show_progress_bar=False)
    for row, score in zip(rows, scores):
        row["reranker_score"] = float(score)
    return sorted(rows, key=lambda row: -row["reranker_score"])


def _mmr(rows, limit):
    remaining = rows.copy()
    selected = []
    vectors = {row["key"]: np.asarray(row.pop("vector")) for row in rows if row.get("vector") is not None}
    while remaining and len(selected) < limit:
        def score(row):
            vector = vectors.get(row["key"])
            redundancy = max((float(np.dot(vector, vectors[s["key"]])) for s in selected
                              if vector is not None and s["key"] in vectors), default=0)
            relevance = 1 / row["first_stage_rank"]
            return 0.7 * relevance - 0.3 * redundancy
        best = max(remaining, key=score)
        selected.append(best)
        remaining.remove(best)
    return selected


def query_variants(query, enabled):
    if not enabled:
        return [query]
    keywords = " ".join(re.findall(r"\b(?:[A-Z]{2,}\d*|\w{5,}|\d+(?:\.\d+)?)\b", query)[:14])
    clauses = re.split(r"\s+(?:and|also)\s+|[;?]\s*", query, maxsplit=2)
    return list(dict.fromkeys(q.strip() for q in [query, keywords, *clauses] if q.strip()))[:3]


def _faiss_baseline(corpus, query, limit):
    """Measure exact dense search over the same Qdrant vectors, without loading serialized indexes."""
    try:
        import faiss
    except ImportError as exc:
        raise ValueError("Install backend/requirements-baseline.txt to run the FAISS baseline.") from exc
    if not corpus:
        return []
    matrix = np.array([item["vector"] for item in corpus], dtype=np.float32)
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    scores, positions = index.search(np.array([query], dtype=np.float32), min(limit, len(corpus)))
    return [{**corpus[position], "score": float(score)} for position, score in zip(positions[0], scores[0])]


async def search(indexes, query, options, vector_engine="qdrant"):
    started = perf_counter()
    if len({i.embedding_model for i in indexes}) > 1:
        raise ValueError("Select indexes with the same embedding model and revision.")
    if not query.strip():
        raise ValueError("Enter a search query.")
    variants = query_variants(query, options.multi_query)
    mode = options.retrieval_mode
    dense = mode == "dense" or (mode == "hybrid" and (options.dense_weight > 0 or options.mmr))
    lexical = mode in ("lexical", "sparse") or (mode == "hybrid" and options.dense_weight < 1)
    if not indexes:
        raise ValueError("Select an index.")
    query_vectors = (await index_embedder(indexes[0]).embed_texts(variants, "query")).vectors if dense else []
    if query_vectors and any(i.embedding_dimensions != len(query_vectors[0]) for i in indexes):
        raise ValueError("Embedding dimensions do not match the index. Rebuild it.")
    qfilter = make_filter(options)
    limit = options.retrieval_k * 2
    results, rankings, weights = {}, [], []
    for index in indexes:
        corpus = await qdrant_store.run(qdrant_store.get_all_vectors, index.collection_name,
                                         None, options.mmr or vector_engine == "faiss", qfilter) if lexical or vector_engine == "faiss" else []
        corpus_vectors = {r["payload"]["chunk_id"]: r["vector"] for r in corpus} if options.mmr else {}
        for number, variant in enumerate(variants):
            if dense:
                if vector_engine == "faiss":
                    rows = await asyncio.to_thread(_faiss_baseline, corpus, query_vectors[number], limit)
                else:
                    rows = await qdrant_store.run(qdrant_store.search, index.collection_name,
                                                  query_vectors[number], limit, qfilter)
                ranks = []
                for rank, row in enumerate(rows, 1):
                    chunk = row["payload"]
                    key = f"{index.id}:{chunk['chunk_id']}"
                    result = results.setdefault(key, {"chunk": chunk, "key": key})
                    result.setdefault("dense_rank", rank)
                    result.setdefault("dense_score", row["score"])
                    result["vector"] = row["vector"]
                    ranks.append(key)
                rankings.append(ranks)
                weights.append(options.dense_weight if mode == "hybrid" else 1)
            if lexical:
                rows = await asyncio.to_thread(_lexical, variant, corpus, limit)
                ranks = []
                for rank, (chunk, score) in enumerate(rows, 1):
                    key = f"{index.id}:{chunk['chunk_id']}"
                    result = results.setdefault(key, {"chunk": chunk, "key": key})
                    result.setdefault("lexical_rank", rank)
                    result.setdefault("lexical_score", score)
                    result.setdefault("vector", corpus_vectors.get(chunk["chunk_id"]))
                    ranks.append(key)
                rankings.append(ranks)
                weights.append(1 - options.dense_weight if mode == "hybrid" else 1)
    scores = reciprocal_rank_fusion(rankings, options.rrf_constant, weights)
    # Single-index, single-query dense/lexical runs retain their native ranking.
    rows = []
    for rank, key in enumerate(sorted(scores, key=lambda k: (-scores[k], k))[:limit], 1):
        rows.append({**results[key], "score": scores[key], "first_stage_rank": rank})
    elapsed = (perf_counter() - started) * 1000
    rerank_ms = None
    if options.rerank and rows:
        rerank_started = perf_counter()
        rows = await asyncio.to_thread(_rerank, query, rows)
        rerank_ms = (perf_counter() - rerank_started) * 1000
        for rank, row in enumerate(rows, 1):
            row["reranked_position"] = rank
    if options.mmr and not options.rerank:
        rows = _mmr(rows, options.retrieval_k)
    final = [{k: v for k, v in row.items() if k not in ("vector", "key")} for row in rows[:options.retrieval_k]]
    return final, {"query": query, "variants": variants, "retrieval_mode": mode,
                   "duration_ms": round(elapsed, 2), "rerank_ms": rerank_ms, "vector_engine": vector_engine,
                   "chunks_retrieved": len(final), "embedding_model": indexes[0].embedding_model,
                   "indexes": [{"id": i.id, "strategy": i.strategy_id, "configuration": i.configuration_hash} for i in indexes]}


async def add_neighbor_candidates(indexes, rows, options):
    """Expand around two ranked hits within the same indexed section and filter scope."""
    if not rows:
        return rows, []
    collections = {index.id: index.collection_name for index in indexes}
    existing = {(r["chunk"]["index_id"], r["chunk"]["chunk_id"]) for r in rows}
    base_filter = make_filter(options)
    supplements = []
    for anchor in rows[:2]:
        chunk = anchor["chunk"]
        path = chunk.get("section_path")
        if not path:
            continue
        position = chunk["chunk_position"]
        conditions = list(base_filter.must or []) if base_filter else []
        conditions.extend([
            FieldCondition(key="section_path", match=MatchValue(value=path)),
            FieldCondition(key="chunk_position", match=MatchAny(any=[position - 1, position + 1])),
        ])
        nearby = await qdrant_store.run(qdrant_store.get_all_vectors, collections[chunk["index_id"]],
                                         2, False, Filter(must=conditions))
        for point in nearby:
            candidate = point["payload"]
            key = (candidate["index_id"], candidate["chunk_id"])
            if key not in existing:
                supplements.append({"chunk": candidate})
                existing.add(key)
    return rows[:2] + supplements + rows[2:], [r["chunk"]["chunk_id"] for r in supplements]


def assemble_context(rows, budget, maximum=6, options=None):
    evidence, selected, used = [], set(), 0
    for row in rows:
        child = row["chunk"]
        parent = child.get("parent")
        if parent and options and (
            (options.section and parent["section_title"] != options.section)
            or (options.page_from and (parent["page_start"] or 0) < options.page_from)
            or (options.page_to and (parent["page_end"] or options.page_to + 1) > options.page_to)
        ):
            parent = None
        if parent and parent["chunk_id"] in selected:
            continue
        chunk = parent if parent and parent["token_count"] <= min(1400, budget - used) else child
        key = chunk["chunk_id"]
        cost = token_count(chunk["original_text"]) + 30
        if key in selected or used + cost > budget:
            continue
        evidence.append({k: v for k, v in chunk.items() if k != "parent"})
        selected.add(key)
        used += cost
        if len(evidence) == maximum:
            break
    return evidence, used
