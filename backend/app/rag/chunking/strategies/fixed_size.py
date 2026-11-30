"""Fixed-size character windows."""
from app.rag.chunking.spans import character_windows


def split(out, c, inputs):
    for start, end in character_windows(out.text, c["chunk_size"], c["overlap"]):
        out.add(start, end, reason="character window")
