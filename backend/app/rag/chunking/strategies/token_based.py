"""Bounded reference-token chunks."""
from app.rag.chunking.spans import token_windows


def split(out, c, inputs):
    for start, end in token_windows(out.text, c["chunk_size"], c["overlap"]):
        out.add(start, end, reason="token window")
