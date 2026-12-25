"""Append-only audit log. The app's DB role may INSERT and SELECT, never UPDATE or DELETE."""

import uuid
from typing import Any

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from opspilot_api.core.db import Base, IdMixin, TenantMixin, TimestampMixin


class AuditEvent(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "audit_events"

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_kind: Mapped[str] = mapped_column(String(20))  # user | system | ai
    action: Mapped[str] = mapped_column(String(100), index=True)
    target_type: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[str | None] = mapped_column(String(100))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


async def record(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    action: str,
    target_type: str,
    target_id: object | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_kind: str = "user",
    details: dict[str, Any] | None = None,
) -> None:
    """Write an audit event inside the caller's transaction (atomic with the change)."""
    db.add(
        AuditEvent(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            actor_kind=actor_kind,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            details=details or {},
        )
    )
