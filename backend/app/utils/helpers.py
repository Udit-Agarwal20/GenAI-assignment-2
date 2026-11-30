import hashlib
import unicodedata
import re
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def md5_string(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def sanitize_filename(name: str) -> str:
    name = unicodedata.normalize("NFKD", name)
    name = re.sub(r"[^\w.\-]", "_", name)
    name = re.sub(r"_{2,}", "_", name)
    return name[:200]


def redact_secrets(data: dict) -> dict:
    """Remove sensitive keys from dicts before logging."""
    sensitive = {"api_key", "google_api_key", "qdrant_api_key", "password", "token"}
    return {k: "***" if k.lower() in sensitive else v for k, v in data.items()}

