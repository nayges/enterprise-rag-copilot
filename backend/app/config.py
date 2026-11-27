"""Application configuration, loaded from environment variables / a git-ignored `.env`."""
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Enterprise RAG Copilot"
    # demo: users are picked with the X-Demo-User header and only loopback clients are accepted.
    # production: every request needs `Authorization: Bearer <user token>`.
    app_mode: Literal["demo", "production"] = "demo"
    demo_allow_remote: bool = False

    database_url: str = "postgresql+psycopg://rag:rag_local_dev@localhost:5433/rag"

    # Vector store. QDRANT_URL empty -> embedded Qdrant (qdrant-client local mode) at QDRANT_PATH,
    # or in memory when QDRANT_PATH is ":memory:".
    qdrant_url: str | None = None
    qdrant_path: str = ":memory:"
    qdrant_collection: str = "rag_chunks"
    qdrant_timeout_seconds: float = 5.0

    # Embeddings: "hashing" = local deterministic feature-hashing embedder (no model download, no API).
    # "openai-compatible" = remote /embeddings endpoint (optional, needs EMBEDDINGS_API_KEY).
    embeddings_provider: Literal["hashing", "openai-compatible"] = "hashing"
    embeddings_dim: int = Field(default=512, ge=64, le=4096)
    embeddings_base_url: str = "https://api.openai.com/v1"
    embeddings_model: str = "text-embedding-3-small"
    embeddings_api_key: SecretStr | None = None

    # Answer generation: "extractive" = deterministic extractive engine (demo default, no LLM).
    # "openai-compatible" = chat-completions LLM with JSON output; citations are still verified.
    llm_provider: Literal["extractive", "openai-compatible"] = "extractive"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: SecretStr | None = None
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    # Retrieval / answering knobs (documented in ARCHITECTURE.md).
    retrieval_top_k: int = Field(default=6, ge=1, le=20)
    retrieval_candidates: int = Field(default=20, ge=5, le=100)
    rrf_k: int = 60
    min_query_coverage: float = Field(default=0.5, ge=0.0, le=1.0)
    max_answer_sentences: int = Field(default=3, ge=1, le=8)

    max_upload_bytes: int = Field(default=5_000_000, ge=1024)
    max_request_bytes: int = Field(default=6_000_000, ge=1024)
    rate_limit_per_minute: int = Field(default=120, ge=1)
    cors_origins: str = "http://localhost:5410,http://127.0.0.1:5410"
    sample_data_dir: str = "../sample-data"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        key = self.llm_api_key.get_secret_value().strip() if self.llm_api_key else ""
        return self.llm_provider == "openai-compatible" and bool(key)

    @property
    def remote_embeddings_enabled(self) -> bool:
        key = self.embeddings_api_key.get_secret_value().strip() if self.embeddings_api_key else ""
        return self.embeddings_provider == "openai-compatible" and bool(key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
