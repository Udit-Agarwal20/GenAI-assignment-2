"""SQLAlchemy models package — import all models so Base.metadata is populated."""
from app.core.database import Base  # noqa: F401
from app.models.document import Document, ProcessingStatus  # noqa: F401
from app.models.chunk import Chunk  # noqa: F401
from app.models.index import Index  # noqa: F401
from app.models.conversation import Conversation, Message  # noqa: F401
from app.models.job import Job  # noqa: F401
from app.models.evaluation import EvaluationRun  # noqa: F401

# alias for database.py import
base = Base

from app.models.preferences import Preferences  # noqa: F401,E402
