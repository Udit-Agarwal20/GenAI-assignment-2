"""Sentence based chunking."""
from app.rag.chunking.spans import sentence_groups


def split(out, c, inputs):
    text = out.text
    for start, end in sentence_groups(text, inputs.sentences, c["max_tokens"], c["overlap_sentences"],
                                      c["max_sentences"], c["min_sentences"]):
        out.add(start, end, reason="sentence group")
