"""Bounded local embedding cache. Keys contain hashes and provider identity only."""
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from time import time

import numpy as np

from app.core.config import settings

_lock = threading.Lock()
_CACHE_LIMIT = 20000


def connection():
    path = Path(settings.embedding_cache_path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(path, timeout=8)
    path.chmod(0o600)
    db.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, value BLOB NOT NULL, stored REAL NOT NULL)")
    return db


def key_for(identity, key):
    task, digest = key
    return f"{identity}:{task}:{digest.hex()}"


def fetch(identity, keys):
    if not settings.embedding_cache_path or not keys:
        return {}
    found = {}
    with _lock, closing(connection()) as db:
        for start in range(0, len(keys), 256):
            mapping = {key_for(identity, k): k for k in keys[start:start + 256]}
            marks = ",".join("?" * len(mapping))
            for key, data in db.execute(f"SELECT key, value FROM vectors WHERE key IN ({marks})", tuple(mapping)):
                vec = np.frombuffer(data, dtype=np.float32)
                if vec.size and np.isfinite(vec).all() and np.linalg.norm(vec) > 0:
                    found[mapping[key]] = vec.astype(float).tolist()
    return found


def save(identity, items):
    if not settings.embedding_cache_path or not items:
        return
    now = time()
    with _lock, closing(connection()) as db, db:
        db.executemany("INSERT OR REPLACE INTO vectors VALUES (?, ?, ?)", [
            (key_for(identity, k), np.asarray(v, dtype=np.float32).tobytes(), now) for k, v in items
        ])
        overflow = db.execute("SELECT COUNT(*) FROM vectors").fetchone()[0] - _CACHE_LIMIT
        if overflow > 0:
            db.execute("DELETE FROM vectors WHERE key IN (SELECT key FROM vectors ORDER BY stored LIMIT ?)", (overflow,))


def clear():
    if settings.embedding_cache_path and Path(settings.embedding_cache_path).is_file():
        with _lock, closing(connection()) as db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("DELETE FROM vectors")
            db.commit()
