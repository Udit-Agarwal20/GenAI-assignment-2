"""Base chunker interface and ChunkResult schema."""
from __future__ import annotations
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class ChunkResult:
    chunk_id: str
    document_id: str
    strategy_id: str
    strategy_version: str
    configuration_hash: str
    original_text: str
    normalized_text: str
    token_count: int
    char_count: int
    page_start: Optional[int]
    page_end: Optional[int]
    section_title: Optional[str]
    section_path: Optional[str]
    source_start_offset: int
    source_end_offset: int
    parent_chunk_id: Optional[str]
    chunk_position: int
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    document_version: Optional[str] = None
    index_id: Optional[str] = None
    embedding_model_id: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    @staticmethod
    def make_chunk_id(document_id: str, strategy_id: str, config_hash: str, offset: int) -> str:
        raw = f"{document_id}:{strategy_id}:{config_hash}:{offset}"
        return hashlib.sha256(raw.encode()).hexdigest()[:32]

    @staticmethod
    def make_config_hash(config: dict) -> str:
        return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]

