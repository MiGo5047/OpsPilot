"""Runs one import job end to end. Called by the Celery worker (or in-process locally)."""

import logging
import uuid

from sqlalchemy import select

from opspilot_api.audit.models import record
from opspilot_api.core.db import tenant_session, utcnow
from opspilot_api.imports import processing
from opspilot_api.imports.models import ImportJob, ImportStatus
from opspilot_api.imports.storage import get_storage
from opspilot_api.inventory.service import apply_import_rows

log = logging.getLogger(__name__)


async def process_import(job_id: uuid.UUID, tenant_id: uuid.UUID) -> None:
    async with tenant_session(tenant_id) as db:
        job = await db.scalar(select(ImportJob).where(ImportJob.id == job_id).with_for_update())
        if job is None or job.status != ImportStatus.QUEUED:
            return  # idempotent: already handled or not visible to this tenant
        job.status = ImportStatus.PROCESSING
        object_key, requested_by = job.object_key, job.requested_by_user_id

    try:
        data = await get_storage().get(object_key)
        result = processing.parse_and_validate(data)
        parquet = processing.to_parquet(result.valid)
        await get_storage().put(
            object_key.rsplit("/", 1)[0] + "/clean.parquet",
            parquet,
            "application/vnd.apache.parquet",
        )
        prof = processing.profile(parquet)
        async with tenant_session(tenant_id) as db:
            created, updated = await apply_import_rows(
                db,
                tenant_id=tenant_id,
                rows=result.valid.to_dicts(),
                import_job_id=job_id,
                actor_user_id=requested_by,
            )
            job = await db.get(ImportJob, job_id)
            assert job is not None
            job.status = ImportStatus.COMPLETED
            job.rows_total = result.rows_total
            job.rows_created = created
            job.rows_updated = updated
            job.rows_rejected = result.rows_total - result.valid.height
            job.errors = result.errors
            job.profile = prof
            job.finished_at = utcnow()
            await record(
                db,
                tenant_id=tenant_id,
                actor_user_id=requested_by,
                action="import.completed",
                target_type="import_job",
                target_id=job_id,
                details={"created": created, "updated": updated, "rejected": job.rows_rejected},
            )
    except Exception as e:
        log.exception("Import %s failed", job_id)
        message = str(e) if isinstance(e, processing.ImportFileError) else "Unexpected error"
        async with tenant_session(tenant_id) as db:
            job = await db.get(ImportJob, job_id)
            if job is not None:
                job.status = ImportStatus.FAILED
                job.errors = [{"line": None, "sku": None, "problems": [message]}]
                job.finished_at = utcnow()
                await record(
                    db,
                    tenant_id=tenant_id,
                    actor_user_id=requested_by,
                    action="import.failed",
                    target_type="import_job",
                    target_id=job_id,
                    details={"error": message},
                )
