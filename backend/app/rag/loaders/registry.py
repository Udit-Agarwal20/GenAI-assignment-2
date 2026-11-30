"""Loader registry — picks the right loader by file extension."""
from __future__ import annotations
from pathlib import Path

from app.rag.loaders.base import BaseLoader, ExtractedDocument
from app.rag.loaders.pdf_loader import PDFLoader
from app.rag.loaders.text_loaders import TextLoader, DocxLoader

_LOADERS: list[BaseLoader] = [PDFLoader(), TextLoader(), DocxLoader()]
SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown", ".docx"}


def load_document(path: Path, document_id: str) -> ExtractedDocument:
    for loader in _LOADERS:
        if loader.can_load(path):
            return loader.load(path, document_id)
    raise ValueError(f"No loader available for file type: {path.suffix}")

