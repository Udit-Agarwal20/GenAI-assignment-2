"""Section aware chunking."""
from app.rag.chunking.spans import SEPARATORS, character_windows


def split(out, c, inputs):
    text = out.text
    for left, right, path in out.sections:
        for a, b in character_windows(text[left:right], c["max_section_size"], 0,
                                      tuple(SEPARATORS.values())):
            start = left + a
            if not a and path and not c["include_heading_in_chunk"]:
                heading_end = text.find("\n", left, right)
                if heading_end >= 0 and text[left:heading_end].strip() == path[-1]:
                    start = heading_end + 1
            out.add(start, left + b, reason="section or size")
