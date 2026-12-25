"""Proposal workflow: AI suggests, a person with proposals:decide approves, the domain
service runs."""

import uuid
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_api.audit.models import record
from opspilot_api.core.db import utcnow
from opspilot_api.inventory import service as inventory
from opspilot_api.inventory.models import MovementReason
from opspilot_api.proposals.models import Proposal, ProposalKind, ProposalStatus

MAX_AI_ADJUSTMENT = 10_000


class ProposalError(Exception):
    pass


class StockAdjustmentPayload(BaseModel):
    product_id: uuid.UUID
    sku: str
    quantity_delta: int = Field(ge=-MAX_AI_ADJUSTMENT, le=MAX_AI_ADJUSTMENT)
    reason: MovementReason


async def propose_stock_adjustment(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    requested_by: uuid.UUID,
    sku: str,
    quantity_delta: int,
    reason: MovementReason,
    rationale: str,
) -> Proposal:
    if quantity_delta == 0:
        raise ProposalError("quantity_delta must not be zero")
    if reason == MovementReason.IMPORT:
        raise ProposalError("Import movements cannot be proposed")
    product = await inventory.get_product_by_sku(db, sku)
    if product is None:
        raise ProposalError(f"No product with SKU {sku}")
    payload = StockAdjustmentPayload(
        product_id=product.id, sku=product.sku, quantity_delta=quantity_delta, reason=reason
    )
    sign = "+" if quantity_delta > 0 else ""
    proposal = Proposal(
        tenant_id=tenant_id,
        kind=ProposalKind.STOCK_ADJUSTMENT,
        status=ProposalStatus.PENDING,
        payload=payload.model_dump(mode="json"),
        summary=(
            f"{sign}{quantity_delta} {product.unit} of {product.name} "
            f"({product.sku}), {reason.value}"
        ),
        rationale=rationale[:4000],
        requested_by_user_id=requested_by,
    )
    db.add(proposal)
    await db.flush()
    await record(
        db,
        tenant_id=tenant_id,
        actor_user_id=requested_by,
        actor_kind="ai",
        action="proposal.created",
        target_type="proposal",
        target_id=proposal.id,
        details={"summary": proposal.summary},
    )
    return proposal


async def list_proposals(
    db: AsyncSession, *, status: ProposalStatus | None = None, limit: int = 100
) -> list[Proposal]:
    stmt = select(Proposal).order_by(Proposal.created_at.desc()).limit(min(limit, 500))
    if status:
        stmt = stmt.where(Proposal.status == status)
    return list((await db.scalars(stmt)).all())


async def _load_pending(db: AsyncSession, proposal_id: uuid.UUID) -> Proposal:
    proposal = await db.scalar(select(Proposal).where(Proposal.id == proposal_id).with_for_update())
    if proposal is None:
        raise ProposalError("Proposal not found")
    if proposal.status != ProposalStatus.PENDING:
        raise ProposalError(f"Proposal is already {proposal.status.value}")
    return proposal


async def approve(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    proposal_id: uuid.UUID,
    decided_by: uuid.UUID,
    note: str,
) -> Proposal:
    proposal = await _load_pending(db, proposal_id)
    # Separation of duties: whoever asked the assistant cannot approve its proposal.
    if proposal.requested_by_user_id == decided_by:
        raise ProposalError("You cannot approve a proposal you requested; ask another manager")

    payload = StockAdjustmentPayload.model_validate(proposal.payload)
    product = await inventory.get_product(db, payload.product_id)
    details: dict[str, Any] = {"summary": proposal.summary}
    if product is None:
        raise ProposalError("Product no longer exists")
    try:
        await inventory.record_movement(
            db,
            tenant_id=tenant_id,
            product=product,
            quantity_delta=payload.quantity_delta,
            reason=payload.reason,
            note=f"Approved AI proposal: {note}".strip(": "),
            actor_user_id=decided_by,
            proposal_id=proposal.id,
        )
    except inventory.InventoryError as e:
        raise ProposalError(str(e)) from e

    proposal.status = ProposalStatus.APPROVED
    proposal.decided_by_user_id = decided_by
    proposal.decided_at = utcnow()
    proposal.decision_note = note[:500]
    await record(
        db,
        tenant_id=tenant_id,
        actor_user_id=decided_by,
        action="proposal.approved",
        target_type="proposal",
        target_id=proposal.id,
        details=details,
    )
    return proposal


async def reject(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    proposal_id: uuid.UUID,
    decided_by: uuid.UUID,
    note: str,
) -> Proposal:
    proposal = await _load_pending(db, proposal_id)
    proposal.status = ProposalStatus.REJECTED
    proposal.decided_by_user_id = decided_by
    proposal.decided_at = utcnow()
    proposal.decision_note = note[:500]
    await record(
        db,
        tenant_id=tenant_id,
        actor_user_id=decided_by,
        action="proposal.rejected",
        target_type="proposal",
        target_id=proposal.id,
        details={"summary": proposal.summary, "note": note[:500]},
    )
    return proposal
