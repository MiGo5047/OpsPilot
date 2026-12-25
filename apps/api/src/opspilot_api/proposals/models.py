import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from opspilot_api.core.db import Base, IdMixin, TenantMixin, TimestampMixin


class ProposalKind(enum.StrEnum):
    STOCK_ADJUSTMENT = "stock_adjustment"


class ProposalStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"


class Proposal(IdMixin, TenantMixin, TimestampMixin, Base):
    """A change the AI suggested. Nothing happens until a person approves it."""

    __tablename__ = "proposals"

    kind: Mapped[ProposalKind] = mapped_column(
        Enum(ProposalKind, name="proposal_kind", values_callable=lambda e: [m.value for m in e])
    )
    status: Mapped[ProposalStatus] = mapped_column(
        Enum(
            ProposalStatus, name="proposal_status", values_callable=lambda e: [m.value for m in e]
        ),
        default=ProposalStatus.PENDING,
        index=True,
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    summary: Mapped[str] = mapped_column(String(300))
    rationale: Mapped[str] = mapped_column(Text, default="")
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str] = mapped_column(String(500), default="")
