from __future__ import annotations
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, SecretStr, field_validator, model_validator
import re
from typing import Optional, Literal


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore", hide_input_in_errors=True)

    # App
    app_name: str = "AXIOM"
    app_version: str = "1.0.0"
    debug: bool = False
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173", "http://127.0.0.1:4173"]

    axiom_hosted: bool = False
    render_external_hostname: str = ""
    hosted_password: SecretStr | None = None
    frontend_dist: str = ""

    # Google AI
    google_api_key: Optional[str] = None

    # LLM
    llm_provider: Literal["disabled", "gemini", "ollama"] = "disabled"
    chat_model: str = "gemini-3.5-flash-lite"

    # Embeddings
    embedding_provider: Literal["gemini", "local"] = "local"
    embedding_model: str = "all-MiniLM-L6-v2"
    gemini_embedding_model: str = "gemini-embedding-001"

    embedding_revision: str = ""
    embedding_cache_path: str = "./data/embeddings.sqlite3"
    reranker_model: str = ""
    ocr_enabled: bool = False
    worker_concurrency: int = Field(2, ge=1, le=8)
    max_document_chars: int = Field(1_000_000, ge=1000, le=5_000_000)
    max_pdf_pages: int = Field(250, ge=1, le=2000)

    # Qdrant
    qdrant_path: str = "./data/qdrant"
    qdrant_url: Optional[str] = None
    qdrant_api_key: Optional[str] = None

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/axiom.db"

    # Storage
    upload_dir: str = "./data/uploads"
    max_upload_size_mb: int = Field(30, ge=1, le=100)

    # RAG
    default_retrieval_k: int = Field(18, ge=1, le=40)
    max_context_tokens: int = Field(4000, ge=256, le=16000)

    # Logging
    log_level: str = "INFO"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma4:e2b"

    @field_validator("allowed_origins")
    @classmethod
    def local_origins(cls, origins):
        if any(not o.startswith(("http://127.0.0.1:", "http://localhost:")) for o in origins):
            raise ValueError("AXIOM single-user mode allows loopback origins only.")
        return origins


    @model_validator(mode="after")
    def hosted_requirements(self):
        if not self.axiom_hosted:
            return self
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", self.render_external_hostname):
            raise ValueError("A trusted hosted domain is required.")
        if not self.hosted_password or len(self.hosted_password.get_secret_value()) < 16:
            raise ValueError("Hosted access requires a password of at least 16 characters.")
        if not self.google_api_key or self.llm_provider != "gemini" or self.embedding_provider != "gemini":
            raise ValueError("The hosted build requires Gemini generation, embeddings, and a Google API key.")
        if not self.frontend_dist:
            raise ValueError("The hosted build requires a frontend build path.")
        return self


settings = Settings()

