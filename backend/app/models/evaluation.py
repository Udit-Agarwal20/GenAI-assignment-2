import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, JSON
from app.core.database import Base


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String)
    strategy_ids = Column(JSON, default=list)
    index_ids = Column(JSON, default=list)
    dataset_path = Column(String)
    config = Column(JSON, default=dict)
    status = Column(String, default="pending")
    results = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime)

