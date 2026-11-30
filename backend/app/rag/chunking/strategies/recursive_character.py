"""Separator-aware character windows."""
from app.rag.chunking.spans import SEPARATORS, character_windows


def split(out, c, inputs):
    patterns = tuple(SEPARATORS[name] for name in c["separators"])
    for start, end in character_windows(out.text, c["chunk_size"], c["overlap"], patterns):
        out.add(start, end, reason="separator or size")
