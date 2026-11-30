"""Single-workspace retrieval preferences."""
from sqlalchemy import JSON, Column, String

from app.core.database import Base


class Preferences(Base):
    __tablename__ = "workspace_preferences"

    id = Column(String, primary_key=True)
    values = Column(JSON, nullable=False, default=dict)
