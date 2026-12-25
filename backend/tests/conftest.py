"""Shared pytest fixture ensuring clean rate-limiter state across tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    from app.rate_limit import get_rate_limiter

    get_rate_limiter().reset()
    yield
    get_rate_limiter().reset()
    os.environ.setdefault("RATE_LIMIT_AUTH_PER_MIN", "20")
