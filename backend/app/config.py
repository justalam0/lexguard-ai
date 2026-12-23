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
    app_version: str = field(default_factory=lambda: os.getenv("APP_VERSION", "0.1.0-day1"))
    author: str = "Mohd Mehtab Alam"

    secret_key: str = field(default_factory=lambda: os.getenv("SECRET_KEY", "dev-only-change-me-in-production"))
    access_token_expire_minutes: int = field(default_factory=lambda: int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120")))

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
    app_version: str = field(default_factory=lambda: os.getenv("APP_VERSION", "0.2.0-day2"))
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
