import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, JSON, Text, ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    type = Column(String, nullable=False)  # ingest | index | evaluate
    status = Column(String, default="pending")  # pending|running|completed|failed|cancelled
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=True)
    progress = Column(JSON, default=lambda: {"current": 0, "total": 0, "message": ""})
    result = Column(JSON)
    error_message = Column(Text)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    started_at = Column(DateTime)
    completed_at = Column(DateTime)

    document = relationship("Document", back_populates="jobs")

