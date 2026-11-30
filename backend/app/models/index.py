import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, DateTime, Text, JSON, ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base


class Index(Base):
    __tablename__ = "indexes"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"))
    strategy_id = Column(String, nullable=False)
    strategy_config = Column(JSON, default=dict)
    configuration_hash = Column(String, index=True)
    embedding_model = Column(String, nullable=False)
    embedding_dimensions = Column(Integer)
    collection_name = Column(String, unique=True, nullable=False)
    chunk_count = Column(Integer, default=0)
    status = Column(String, default="pending")
    error_message = Column(Text)
    index_size_bytes = Column(Integer)
    manifest = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    document = relationship("Document", back_populates="indexes")
    chunks = relationship(
        "Chunk",
        foreign_keys="Chunk.index_id",
        primaryjoin="Index.id == Chunk.index_id",
    )

