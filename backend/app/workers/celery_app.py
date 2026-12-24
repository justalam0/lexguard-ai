"""Celery application configuration with Redis broker and eager local fallback."""

from __future__ import annotations

from app.config import get_settings

settings = get_settings()

try:
    from celery import Celery  # type: ignore

    celery_app = Celery(
        "lexguard",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
    )
    celery_app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        task_always_eager=settings.task_eager,
        task_eager_propagates=False,
        worker_prefetch_multiplier=1,
        task_acks_late=True,
    )
except Exception:
    celery_app = None
