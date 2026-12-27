"""Minimal environment-driven settings for LexGuard AI (Day 1)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_dotenv(REPO_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    app_name: str = field(default_factory=lambda: os.getenv("APP_NAME", "LexGuard AI"))
    app_version: str = field(default_factory=lambda: os.getenv("APP_VERSION", "1.0.0"))
    author: str = "Mohd Mehtab Alam"

    secret_key: str = field(default_factory=lambda: os.getenv("SECRET_KEY", "dev-only-change-me-in-production"))
    access_token_expire_minutes: int = field(default_factory=lambda: int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120")))

    # Day 8 / Phase 1 — Rate limiting & proxy trust controls
    rate_limit_enabled: bool = field(
        default_factory=lambda: os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() in {"1", "true", "yes"}
    )
    trust_proxy_headers: bool = field(
        default_factory=lambda: os.getenv("TRUST_PROXY_HEADERS", "false").strip().lower() in {"1", "true", "yes"}
    )
    admin_emails: list[str] = field(
        default_factory=lambda: [
            x.strip().lower() for x in os.getenv("ADMIN_EMAILS", "").split(",") if x.strip()
        ]
    )
    rate_limit_auth_per_min: int = field(default_factory=lambda: int(os.getenv("RATE_LIMIT_AUTH_PER_MIN", "20")))
    rate_limit_upload_per_min: int = field(default_factory=lambda: int(os.getenv("RATE_LIMIT_UPLOAD_PER_MIN", "12")))
    rate_limit_heavy_per_min: int = field(default_factory=lambda: int(os.getenv("RATE_LIMIT_HEAVY_PER_MIN", "30")))
    rate_limit_default_per_min: int = field(default_factory=lambda: int(os.getenv("RATE_LIMIT_DEFAULT_PER_MIN", "120")))

    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", f"sqlite:///{(REPO_ROOT / 'lexguard.db').as_posix()}")
    )
    storage_local_root: str = field(
        default_factory=lambda: os.getenv("STORAGE_LOCAL_ROOT", str(REPO_ROOT / "storage" / "private"))
    )
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "20")))
    max_pdf_pages: int = field(default_factory=lambda: int(os.getenv("MAX_PDF_PAGES", "100")))
    ocr_provider: str = field(default_factory=lambda: os.getenv("OCR_PROVIDER", "auto"))
    ocr_min_confidence: float = field(default_factory=lambda: float(os.getenv("OCR_MIN_CONFIDENCE", "0.60")))

    # Day 4 — Hybrid search & reranker settings
    reranker_provider: str = field(default_factory=lambda: os.getenv("RERANKER_PROVIDER", "auto"))
    reranker_model: str = field(default_factory=lambda: os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-base"))
    rrf_k: int = field(default_factory=lambda: int(os.getenv("RRF_K", "60")))
    retrieval_dense_k: int = field(default_factory=lambda: int(os.getenv("RETRIEVAL_DENSE_K", "20")))
    retrieval_bm25_k: int = field(default_factory=lambda: int(os.getenv("RETRIEVAL_BM25_K", "20")))
    rerank_candidates_k: int = field(default_factory=lambda: int(os.getenv("RERANK_CANDIDATES_K", "15")))
    max_evidence_tokens: int = field(default_factory=lambda: int(os.getenv("MAX_EVIDENCE_TOKENS", "1600")))

    # Day 6 — Celery / Redis background worker settings
    redis_url: str = field(default_factory=lambda: os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    celery_broker_url: str = field(default_factory=lambda: os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0"))
    celery_result_backend: str = field(default_factory=lambda: os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1"))
    task_eager: bool = field(default_factory=lambda: os.getenv("TASK_EAGER", "true").strip().lower() in {"1", "true", "yes"})

    # Day 3 — Embeddings, Qdrant & LLM provider settings
    qdrant_mode: str = field(default_factory=lambda: os.getenv("QDRANT_MODE", "local"))
    qdrant_url: str = field(default_factory=lambda: os.getenv("QDRANT_URL", "http://localhost:6333"))
    qdrant_path: str = field(default_factory=lambda: os.getenv("QDRANT_PATH", str(REPO_ROOT / "qdrant_data")))
    qdrant_collection: str = field(default_factory=lambda: os.getenv("QDRANT_COLLECTION", "lexguard_chunks"))
    qdrant_api_key: str = field(default_factory=lambda: os.getenv("QDRANT_API_KEY", ""))

    embedding_provider: str = field(default_factory=lambda: os.getenv("EMBEDDING_PROVIDER", "auto"))
    embedding_model: str = field(default_factory=lambda: os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3"))
    embedding_dim: int = field(default_factory=lambda: int(os.getenv("EMBEDDING_DIM", "384")))

    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "auto"))
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    nvidia_api_key: str = field(default_factory=lambda: os.getenv("NVIDIA_API_KEY", ""))
    nvidia_base_url: str = field(
        default_factory=lambda: os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
    )
    nvidia_model: str = field(default_factory=lambda: os.getenv("NVIDIA_MODEL", "meta/llama-3.1-70b-instruct"))
    llm_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("LLM_TIMEOUT_SECONDS", "30")))
    llm_max_retries: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_RETRIES", "2")))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            x.strip()
            for x in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
            if x.strip()
        ]
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()


_WEAK_SECRET_MARKERS = {"dev-only-change-me-in-production", "change-this-to-a-long-random-secret-key", "secret", "changeme"}


def validate_security_config(settings: Settings | None = None) -> None:
    """Fail closed in production if SECRET_KEY is missing, weak, or left as a template placeholder."""
    cfg = settings or get_settings()
    if cfg.app_env.lower() in {"production", "prod"}:
        if not cfg.secret_key or len(cfg.secret_key) < 32 or cfg.secret_key.lower() in _WEAK_SECRET_MARKERS:
            raise RuntimeError(
                "Refusing to start in production with a weak or default SECRET_KEY. "
                "Provide a unique random SECRET_KEY of at least 32 characters."
            )
        if "*" in cfg.cors_origins:
            raise RuntimeError("Wildcard CORS origin '*' is disallowed in production.")
