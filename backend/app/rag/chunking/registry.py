"""Chunking strategy registry and metadata."""
from __future__ import annotations

from app.rag.chunking.spans import SEPARATORS
from app.rag.chunking.strategies import (
    adaptive_hybrid, fixed_size, hierarchical, proposition_based, recursive_character, section_aware, semantic, sentence_based, sliding_window, token_based,
)

STRATEGY_METADATA: dict[str, dict] = {
    "fixed_size": {
        "id": "fixed_size",
        "name": "Fixed-Size Character",
        "description": "Split text using configurable character limits with optional overlap. Fast, deterministic, baseline strategy.",
        "requires_embedding": False,
        "requires_llm": False,
        "params": [
            {"name": "chunk_size", "label": "Chunk Size (chars)", "type": "int", "default": 1000, "min": 100, "max": 10000, "step": 100},
            {"name": "overlap", "label": "Overlap (chars)", "type": "int", "default": 200, "min": 0, "max": 2000, "step": 50},
        ],
    },
    "sliding_window": {
        "id": "sliding_window",
        "name": "Sliding Window",
        "description": "Overlapping token windows over the full document. Ensures no content is missed with configurable stride.",
        "requires_embedding": False,
        "requires_llm": False,
        "params": [
            {"name": "window_size", "label": "Window Size (tokens)", "type": "int", "default": 800, "min": 50, "max": 4000, "step": 50},
            {"name": "overlap", "label": "Overlap (tokens)", "type": "int", "default": 120, "min": 0, "max": 1000, "step": 20},
        ],
    },
    "recursive_character": {
        "id": "recursive_character",
        "name": "Recursive Character",
        "description": "Recursively splits using a priority list of separators: paragraphs → lines → sentences → words → characters.",
        "requires_embedding": False,
        "requires_llm": False,
        "params": [
            {"name": "chunk_size", "label": "Target Size (chars)", "type": "int", "default": 1000, "min": 100, "max": 10000, "step": 100},
            {"name": "overlap", "label": "Overlap (chars)", "type": "int", "default": 100, "min": 0, "max": 500, "step": 25},
        ],
    },
    "token_based": {
        "id": "token_based",
        "name": "Token-Based",
        "description": "Precise token counting using cl100k_base tokenizer. Uses the cl100k_base reference tokenizer.",
        "requires_embedding": False,
        "requires_llm": False,
        "params": [
            {"name": "chunk_size", "label": "Chunk Size (tokens)", "type": "int", "default": 512, "min": 32, "max": 4096, "step": 32},
            {"name": "overlap", "label": "Overlap (tokens)", "type": "int", "default": 64, "min": 0, "max": 512, "step": 16},
        ],
    },
    "sentence_based": {
        "id": "sentence_based",
        "name": "Sentence-Based",
        "description": "Groups complete sentences into chunks. Preserves semantic sentence boundaries and handles abbreviations.",
        "requires_embedding": False,
        "requires_llm": False,
        "params": [
            {"name": "max_sentences", "label": "Max Sentences", "type": "int", "default": 5, "min": 1, "max": 20, "step": 1},
            {"name": "max_tokens", "label": "Max Tokens", "type": "int", "default": 512, "min": 50, "max": 2000, "step": 50},
            {"name": "overlap_sentences", "label": "Overlap Sentences", "type": "int", "default": 1, "min": 0, "max": 5, "step": 1},
        ],
    },
    "semantic": {
        "id": "semantic",
        "name": "Semantic",
        "description": "Embedding-based breakpoint detection. Splits where topic/meaning shifts. Preserves the original project's approach.",
        "requires_embedding": True,
        "requires_llm": False,
        "params": [
            {"name": "breakpoint_method", "label": "Breakpoint Method", "type": "select", "default": "percentile", "options": ["percentile", "std", "iqr", "gradient"]},
            {"name": "threshold", "label": "Threshold", "type": "float", "default": 90.0, "min": 0.0, "max": 100.0, "step": 1.0},
            {"name": "buffer_size", "label": "Buffer Size", "type": "int", "default": 1, "min": 0, "max": 5, "step": 1},
            {"name": "min_chunk_size", "label": "Min Size (chars)", "type": "int", "default": 100, "min": 10, "max": 500, "step": 10},
            {"name": "max_chunk_size", "label": "Max Size (chars)", "type": "int", "default": 2000, "min": 200, "max": 8000, "step": 100},
        ],
    },
    "section_aware": {
        "id": "section_aware",
        "name": "Section-Aware",
        "description": "Splits at document structural boundaries: headings, numbered sections, and policy clauses.",
        "requires_embedding": False,
        "requires_llm": False,
        "params": [
            {"name": "max_section_size", "label": "Max Section Size (chars)", "type": "int", "default": 2000, "min": 200, "max": 10000, "step": 100},
            {"name": "include_heading_in_chunk", "label": "Include Heading", "type": "bool", "default": True},
        ],
    },
    "hierarchical": {
        "id": "hierarchical",
        "name": "Hierarchical Parent-Child",
        "description": "Creates large parent chunks with smaller searchable children. Retrieve children for precision, expand to parent for context.",
        "requires_embedding": False,
        "requires_llm": False,
        "params": [
            {"name": "parent_size", "label": "Parent Size (tokens)", "type": "int", "default": 1200, "min": 100, "max": 4000, "step": 100},
            {"name": "child_size", "label": "Child Size (tokens)", "type": "int", "default": 300, "min": 50, "max": 1000, "step": 50},
            {"name": "child_overlap", "label": "Child Overlap (tokens)", "type": "int", "default": 40, "min": 0, "max": 200, "step": 10},
        ],
    },
    "proposition_based": {
        "id": "proposition_based",
        "name": "Proposition-Based",
        "description": "Transforms passages into atomic, self-contained factual propositions using an LLM. Falls back to sentence splitting if LLM unavailable.",
        "requires_embedding": False,
        "requires_llm": True,
        "params": [
            {"name": "passage_size", "label": "Passage Size (chars)", "type": "int", "default": 500, "min": 100, "max": 2000, "step": 100},
            {"name": "fallback_to_sentences", "label": "Fallback to Sentences", "type": "bool", "default": True},
        ],
    },
    "adaptive_hybrid": {
        "id": "adaptive_hybrid",
        "name": "Adaptive Hybrid",
        "description": "Combines structure detection, paragraph and sentence boundaries, and token budgets. Adapts to document characteristics.",
        "requires_embedding": True,
        "requires_llm": False,
        "params": [
            {"name": "max_tokens", "label": "Max Tokens", "type": "int", "default": 600, "min": 100, "max": 2000, "step": 50},
            {"name": "min_tokens", "label": "Min Tokens", "type": "int", "default": 80, "min": 10, "max": 500, "step": 10},
            {"name": "overlap_sentences", "label": "Overlap Sentences", "type": "int", "default": 1, "min": 0, "max": 3, "step": 1},
            {"name": "prefer_sections", "label": "Prefer Sections", "type": "bool", "default": True},
        ],
    },
}


STRATEGY_METADATA["sentence_based"]["params"].append(
    {"name": "min_sentences", "label": "Minimum sentences", "type": "int", "default": 1, "min": 1, "max": 20, "step": 1}
)
STRATEGY_METADATA["recursive_character"]["params"].append(
    {"name": "separators", "label": "Separator priority", "type": "list", "default": list(SEPARATORS)}
)
STRATEGY_METADATA["semantic"]["params"].append(
    {"name": "semantic_model", "label": "Boundary embedding model", "type": "text", "default": ""}
)


def validate_config(strategy_id: str, supplied: dict | None = None) -> dict:
    if strategy_id not in STRATEGY_METADATA:
        raise ValueError("Unknown chunking strategy.")
    supplied = supplied or {}
    fields = {p["name"]: p for p in STRATEGY_METADATA[strategy_id]["params"]}
    if supplied.keys() - fields.keys():
        raise ValueError("Unknown strategy parameter.")
    result = {}
    for name, field in fields.items():
        value = supplied.get(name, field["default"])
        kind = field["type"]
        valid = {
            "int": type(value) is int,
            "float": type(value) in (int, float),
            "bool": type(value) is bool,
            "select": value in field.get("options", ()),
            "text": isinstance(value, str) and len(value) <= 180,
            "list": isinstance(value, list) and all(isinstance(v, str) and v in SEPARATORS for v in value),
        }[kind]
        if not valid or (kind in ("int", "float") and not field["min"] <= value <= field["max"]):
            raise ValueError(f"Invalid value for {name}.")
        result[name] = value
    if strategy_id == "semantic" and result["breakpoint_method"] in ("std", "iqr"):
        if "threshold" not in supplied:
            result["threshold"] = 2.0 if result["breakpoint_method"] == "std" else 1.5
        if result["threshold"] > 10:
            raise ValueError("Use a multiplier from 0 to 10 for standard deviation or IQR.")
    for smaller, larger, strict in [
        ("overlap", "chunk_size", True), ("overlap", "window_size", True),
        ("child_overlap", "child_size", True), ("child_size", "parent_size", False),
        ("min_chunk_size", "max_chunk_size", False), ("min_tokens", "max_tokens", False),
        ("min_sentences", "max_sentences", False), ("overlap_sentences", "max_sentences", True),
    ]:
        if smaller in result and larger in result and result[smaller] + int(strict) > result[larger]:
            raise ValueError(f"{smaller} must {'be smaller than' if strict else 'not exceed'} {larger}.")
    return result


STRATEGY_REGISTRY = {
    "fixed_size": fixed_size.split,
    "sliding_window": sliding_window.split,
    "recursive_character": recursive_character.split,
    "token_based": token_based.split,
    "sentence_based": sentence_based.split,
    "semantic": semantic.split,
    "section_aware": section_aware.split,
    "hierarchical": hierarchical.split,
    "proposition_based": proposition_based.split,
    "adaptive_hybrid": adaptive_hybrid.split,
}
