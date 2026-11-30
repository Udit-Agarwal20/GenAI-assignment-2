import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, DateTime, Text, JSON, ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base


class Chunk(Base):
    __tablename__ = "chunks"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    chunk_id = Column(String, unique=True, index=True, nullable=False)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    index_id = Column(String, ForeignKey("indexes.id", ondelete="CASCADE"), nullable=True)
    strategy_id = Column(String, nullable=False)
    strategy_version = Column(String, default="1.0")
    configuration_hash = Column(String)
    original_text = Column(Text, nullable=False)
    normalized_text = Column(Text)
    token_count = Column(Integer)
    char_count = Column(Integer)
    page_start = Column(Integer)
    page_end = Column(Integer)
    section_title = Column(String)
    section_path = Column(String)
    source_start_offset = Column(Integer)
    source_end_offset = Column(Integer)
    parent_chunk_id = Column(String, ForeignKey("chunks.id", ondelete="SET NULL"), nullable=True)
    chunk_position = Column(Integer)
    embedding_model_id = Column(String)
    metadata_ = Column("metadata", JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    document = relationship("Document", back_populates="chunks")
    children = relationship("Chunk", foreign_keys=[parent_chunk_id])

