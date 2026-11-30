"""Offset-preserving splitting over immutable extracted text."""
import os
import re
from pathlib import Path
from bisect import bisect_right
from functools import lru_cache

import tiktoken

from app.rag.chunking.base import ChunkResult
from app.rag.preprocessing.text_processor import TextProcessor


@lru_cache(maxsize=1)
def encoding():
    location = Path(__file__).resolve().parents[3] / "data" / "tiktoken"
    os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(location))
    try:
        return tiktoken.get_encoding("cl100k_base")
    except OSError as exc:
        raise RuntimeError("Tokenizer vocabulary is unavailable. Run the tokenizer setup command.") from exc


def token_count(text):
    return len(encoding().encode_ordinary(text))


def token_windows(text, size, overlap=0):
    if not 0 <= overlap < size:
        raise ValueError("Overlap must be smaller than the token window.")
    # Token boundaries can bisect a multibyte character. Only cut at boundaries
    # that map to complete source characters.
    offsets = {0: 0}
    byte_offset = 0
    for index, char in enumerate(text, 1):
        byte_offset += len(char.encode())
        offsets[byte_offset] = index
    boundaries = [(0, 0)]
    byte_offset = 0
    for position, token in enumerate(encoding().encode_ordinary(text), 1):
        byte_offset += len(encoding().decode_single_token_bytes(token))
        if byte_offset in offsets:
            boundaries.append((position, offsets[byte_offset]))
    positions = [position for position, _ in boundaries]
    left = 0
    while left < len(boundaries) - 1:
        right = bisect_right(positions, positions[left] + size) - 1
        while right > left and token_count(text[boundaries[left][1]:boundaries[right][1]]) > size:
            right -= 1
        if right <= left:
            raise ValueError("Token budget is too small for a complete source character.")
        yield boundaries[left][1], boundaries[right][1]
        if right == len(boundaries) - 1:
            break
        left = max(left + 1, bisect_right(positions, positions[right] - overlap) - 1)


_SENTENCE_END = re.compile(r"(?<=[.!?。！？])\s+|\n(?=\s*(?:[-•*]|\d+[.)])\s)|\n\n+")
_ABBREVIATION = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof|Inc|Ltd|Co|vs|etc|e\.g|i\.e|[A-Z])\.$", re.I)


def sentences(text):
    start = 0
    for match in _SENTENCE_END.finditer(text):
        if _ABBREVIATION.search(text[max(start, match.start() - 12):match.start()]):
            continue
        yield start, match.end()
        start = match.end()
    if start < len(text):
        yield start, len(text)


def sections(text):
    processor = TextProcessor()
    starts = [(m.start(), m.group().strip()) for m in re.finditer(r"[^\n]+", text)
              if processor.detect_headings(m.group())]
    if not starts or starts[0][0] > 0:
        starts.insert(0, (0, ""))
    path = []
    for i, (start, heading) in enumerate(starts):
        if heading:
            numbered = re.match(r"^(\d+(?:\.\d+)*)\.?\s+", heading)
            level = len(numbered[1].split(".")) if numbered else max(1, len(heading) - len(heading.lstrip("#")))
            path = path[:level - 1] + [heading]
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        yield start, end, tuple(path)


def character_windows(text, size, overlap, patterns=()):
    if not 0 <= overlap < size:
        raise ValueError("Overlap must be smaller than chunk size.")
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            lower = start + max(overlap + 1, size // 3)
            for pattern in patterns:
                matches = list(pattern.finditer(text, lower, end))
                if matches:
                    end = matches[-1].end()
                    break
        yield start, end
        if end == len(text):
            break
        start = end - overlap


SEPARATORS = {
    "section": re.compile(r"\n(?=\s*(?:#{1,6}\s|\d+(?:\.\d+)*\.?\s+[A-Z]))"),
    "paragraph": re.compile(r"\n\n+"),
    "line": re.compile(r"\n"),
    "sentence": _SENTENCE_END,
    "word": re.compile(r"\s+"),
}


def sentence_groups(text, units, size, overlap=0, max_sentences=10000, min_sentences=1):
    """Greedily retain sentence boundaries, splitting an oversized sentence by tokens."""
    start = 0
    while start < len(units):
        left, right = units[start]
        if token_count(text[left:right]) > size:
            yield from ((left + a, left + b) for a, b in token_windows(text[left:right], size))
            start += 1
            continue
        end = start + 1
        while end < len(units) and end - start < max_sentences:
            next_right = units[end][1]
            if token_count(text[left:next_right]) > size:
                break
            remaining = len(units) - (end + 1)
            if 0 < remaining < min_sentences <= end - start and len(units) - start > max_sentences:
                break
            right = next_right
            end += 1
        yield left, right
        start = max(start + 1, end - overlap) if end < len(units) else end


class ChunkBuilder:
    def __init__(self, text, document_id, strategy_id, config, page_map=(), document_version=None):
        self.text = text
        self.document_id = document_id
        self.document_version = document_version
        self.strategy_id = strategy_id
        self.config_hash = ChunkResult.make_config_hash(config)
        self.pages = page_map
        self.sections = list(sections(text))
        self.starts = [start for start, _, _ in self.sections]
        self.chunks = []

    def add(self, start, end, *, parent=None, reason=None, is_parent=False, **extra):
        value = self.text[start:end]
        if not value.strip():
            return None
        path = self.sections[max(0, bisect_right(self.starts, start) - 1)][2]
        pages = [p for left, right, p in self.pages if start < right and end > left]
        key = f"{self.document_id}:{self.document_version}:{end}:{parent or ''}:{is_parent}:2.0"
        chunk_id = ChunkResult.make_chunk_id(key, self.strategy_id, self.config_hash, start)
        self.chunks.append(ChunkResult(
            chunk_id=chunk_id, document_id=self.document_id, strategy_id=self.strategy_id,
            strategy_version="2.0", configuration_hash=self.config_hash, original_text=value,
            normalized_text=" ".join(TextProcessor().clean(value).split()),
            token_count=token_count(value), char_count=len(value),
            page_start=min(pages, default=None), page_end=max(pages, default=None),
            section_title=path[-1] if path else None, section_path=" > ".join(path) or None,
            source_start_offset=start, source_end_offset=end, parent_chunk_id=parent,
            chunk_position=len(self.chunks), document_version=self.document_version,
            metadata={"boundary_reason": reason, "is_parent": is_parent, **extra},
        ))
        return chunk_id
