"""Proposition based chunking."""
from app.rag.chunking.spans import SEPARATORS, character_windows, sentences


def split(out, c, inputs):
    text = out.text
    for left, right in character_windows(text, c["passage_size"], 0, tuple(SEPARATORS.values())):
        if left in inputs.propositions:
            for a, b, prop in inputs.propositions[left]:
                out.add(a, b, reason="LLM-selected exact source span", proposition=prop, fallback=False)
        elif c["fallback_to_sentences"]:
            for a, b in sentences(text[left:right]):
                out.add(left + a, left + b, reason="deterministic sentence fallback", fallback=True)
        else:
            raise ValueError("A passage has no validated propositions. Enable sentence fallback or configure a provider.")
