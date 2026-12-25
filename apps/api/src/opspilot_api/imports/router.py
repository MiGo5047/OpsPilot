import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from opspilot_api.audit.models import record
from opspilot_api.auth.deps import Principal, TenantDB, require
from opspilot_api.auth.permissions import Permission
from opspilot_api.core.config import get_settings
from opspilot_api.core.db import tenant_session
from opspilot_api.imports.jobs import process_import
from opspilot_api.imports.models import ImportJob, ImportStatus
from opspilot_api.imports.storage import get_storage

router = APIRouter(prefix="/imports", tags=["imports"])

Runner = Annotated[Principal, Depends(require(Permission.IMPORTS_RUN))]
Reader = Annotated[Principal, Depends(require(Permission.INVENTORY_READ))]

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {"text/csv", "application/vnd.ms-excel", "application/csv", "text/plain", ""}


class ImportJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    status: ImportStatus
    rows_total: int
    rows_created: int
    rows_updated: int
    rows_rejected: int
    errors: list[dict[str, Any]]
    profile: dict[str, Any]
    created_at: datetime
    finished_at: datetime | None


@router.post("", response_model=ImportJobOut, status_code=status.HTTP_202_ACCEPTED)
async def upload(principal: Runner, file: UploadFile, background: BackgroundTasks) -> ImportJobOut:
    filename = (file.filename or "upload.csv")[:255]
    if not filename.lower().endswith(".csv") or (file.content_type or "") not in ALLOWED_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a .csv file")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "File is larger than 10 MB")
    if not data.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "File is empty")

    job_id = uuid.uuid4()
    key = f"tenants/{principal.tenant_id}/imports/{job_id}/source.csv"
    await get_storage().put(key, data, "text/csv")

    # Commit the job row before enqueueing so the worker can always see it.
    async with tenant_session(principal.tenant_id) as db:
        job = ImportJob(
            id=job_id,
            tenant_id=principal.tenant_id,
            filename=filename,
            object_key=key,
            status=ImportStatus.QUEUED,
            requested_by_user_id=principal.user_id,
        )
        db.add(job)
        await record(
            db,
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            action="import.uploaded",
            target_type="import_job",
            target_id=job_id,
            details={"filename": filename, "bytes": len(data)},
        )
        await db.flush()
        await db.refresh(job)
        out = ImportJobOut.model_validate(job)

    if get_settings().celery_eager:
        background.add_task(process_import, job_id, principal.tenant_id)
    else:
        from opspilot_api.worker import process_import_task

        process_import_task.delay(str(job_id), str(principal.tenant_id))
    return out


@router.get("", response_model=list[ImportJobOut])
async def list_jobs(_: Reader, db: TenantDB) -> list[ImportJobOut]:
    rows = await db.scalars(select(ImportJob).order_by(ImportJob.created_at.desc()).limit(50))
    return [ImportJobOut.model_validate(r) for r in rows]


@router.get("/{job_id}", response_model=ImportJobOut)
async def get_job(_: Reader, db: TenantDB, job_id: uuid.UUID) -> ImportJobOut:
    job = await db.get(ImportJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Import not found")
    return ImportJobOut.model_validate(job)
