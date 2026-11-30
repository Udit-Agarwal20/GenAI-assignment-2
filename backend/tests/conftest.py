"""Isolate test persistence from the developer's workspace."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

_workspace = TemporaryDirectory(prefix="axiom-tests-")
_root = Path(_workspace.name)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_root / 'workspace.db'}"
os.environ["EMBEDDING_CACHE_PATH"] = str(_root / "embeddings.sqlite3")
os.environ["UPLOAD_DIR"] = str(_root / "uploads")
os.environ["QDRANT_PATH"] = str(_root / "qdrant")
os.environ["LLM_PROVIDER"] = "disabled"
os.environ["EMBEDDING_PROVIDER"] = "local"
os.environ.pop("QDRANT_URL", None)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
