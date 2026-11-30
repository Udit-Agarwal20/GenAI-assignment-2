"""Semantic chunking."""
import numpy as np

from app.rag.chunking.spans import SEPARATORS, character_windows


def split(out, c, inputs):
    text = out.text
    cuts = semantic_cuts(inputs.sentences, inputs.vectors, c)
    left = 0
    for right in sorted(cuts | {len(text)}):
        if right - left < c["min_chunk_size"] and right < len(text):
            continue
        for a, b in character_windows(text[left:right], c["max_chunk_size"], 0,
                                      (SEPARATORS["sentence"], SEPARATORS["word"])):
            out.add(left + a, left + b, reason="semantic boundary" if right in cuts else "size or end")
        left = right


def semantic_cuts(units, vectors, config):
    if vectors is None or len(vectors) < 2:
        return set()
    buffer = config["buffer_size"]
    distances = []
    for i in range(1, len(vectors)):
        a = vectors[max(0, i - buffer - 1):i].mean(axis=0)
        b = vectors[i:i + buffer + 1].mean(axis=0)
        distances.append(1 - np.dot(a, b) / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-12))
    d = np.asarray(distances)
    method, threshold = config["breakpoint_method"], config["threshold"]
    if method == "std":
        cutoff = d.mean() + threshold * d.std()
    elif method == "iqr":
        low, high = np.percentile(d, [25, 75])
        cutoff = high + threshold * (high - low)
    else:
        if method == "gradient":
            if len(d) < 2:
                return set()
            d = abs(np.gradient(d))
        cutoff = np.percentile(d, threshold)
    return {units[i][1] for i in np.flatnonzero(d > cutoff)}

