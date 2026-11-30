"""Hierarchical chunking."""
from app.rag.chunking.spans import token_windows


def split(out, c, inputs):
    text = out.text
    for left, right in token_windows(text, c["parent_size"]):
        parent = out.add(left, right, is_parent=True, reason="parent token budget")
        for a, b in token_windows(text[left:right], c["child_size"], c["child_overlap"]):
            out.add(left + a, left + b, parent=parent, reason="child token budget")
