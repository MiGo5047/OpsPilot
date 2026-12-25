"""Celery application. Start with: celery -A opspilot_api.worker worker -l info"""

import uuid

from celery import Celery

from opspilot_api.core import aio
from opspilot_api.core.config import get_settings

settings = get_settings()

celery_app = Celery("opspilot", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True,  # redeliver if a worker dies mid-task; tasks are idempotent
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_serializer="json",
    accept_content=["json"],
    result_expires=60 * 60 * 24,
    task_default_queue="opspilot",
)


@celery_app.task(name="imports.process", max_retries=3, default_retry_delay=30)  # type: ignore[untyped-decorator]
def process_import_task(job_id: str, tenant_id: str) -> None:
    from opspilot_api.imports.jobs import process_import

    aio.run(process_import(uuid.UUID(job_id), uuid.UUID(tenant_id)))
