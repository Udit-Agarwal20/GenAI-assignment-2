"""Overlapping token windows with an independently configurable window size."""
from app.rag.chunking.spans import token_windows


def split(out, c, inputs):
    for start, end in token_windows(out.text, c["window_size"], c["overlap"]):
        out.add(start, end, reason="sliding token window")
