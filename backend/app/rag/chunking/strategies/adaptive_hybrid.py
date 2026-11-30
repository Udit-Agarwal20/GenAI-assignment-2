"""Adaptive hybrid chunking."""
from app.rag.chunking.spans import sentence_groups, sentences, token_count
from app.rag.chunking.strategies.semantic import semantic_cuts


def split(out, c, inputs):
    text = out.text
    cuts = semantic_cuts(inputs.sentences, inputs.vectors, {"buffer_size": 1, "threshold": 85,
                                           "breakpoint_method": "percentile"})
    ranges = out.sections if c["prefer_sections"] else [(0, len(text), ())]
    for left, right, _ in ranges:
        segment = text[left:right]
        if token_count(segment) <= c["max_tokens"]:
            out.add(left, right, reason="coherent section within token budget")
            continue
        parent = out.add(left, right, is_parent=True, reason="oversized source section")
        groups = []
        cursor = left
        for cut in sorted(x for x in cuts if left < x < right) + [right]:
            if cut == right or token_count(text[cursor:cut]) >= c["min_tokens"]:
                groups.append((cursor, cut))
                cursor = cut
        for a, b in groups:
            sub = text[a:b]
            for x, y in sentence_groups(sub, list(sentences(sub)), c["max_tokens"], c["overlap_sentences"]):
                out.add(a + x, a + y, parent=parent,
                        reason="semantic shift" if a + y in cuts else "sentence token budget")
