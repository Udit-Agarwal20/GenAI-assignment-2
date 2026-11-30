"""BM25 sparse retriever."""
from __future__ import annotations
import re
from typing import Optional

from rank_bm25 import BM25Okapi


class BM25Retriever:
    def __init__(self) -> None:
        self._bm25: Optional[BM25Okapi] = None
        self._chunks: list[dict] = []

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return re.findall(r'\b\w+(?:[.-]\w+)*\b', text.lower())

    def index(self, chunks: list[dict]) -> None:
        self._chunks = chunks
        corpus = [self._tokenize(f"{c.get('section_title') or ''} {c.get('original_text', '')}") for c in chunks]
        self._bm25 = BM25Okapi(corpus) if any(corpus) else None
        if self._bm25:
            # Keep exact terminology useful even in very small collections.
            self._bm25.idf = {k: max(v, 0.01) for k, v in self._bm25.idf.items()}

    def search(self, query: str, top_k: int = 10) -> list[tuple[dict, float]]:
        if self._bm25 is None or not self._chunks:
            return []
        tokens = self._tokenize(query)
        scores = self._bm25.get_scores(tokens)
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[:top_k]
        return [(self._chunks[i], float(score)) for i, score in ranked if score > 0]

