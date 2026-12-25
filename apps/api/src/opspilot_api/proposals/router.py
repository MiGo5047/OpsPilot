import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from opspilot_api.auth.deps import Principal, TenantDB, require
from opspilot_api.auth.permissions import Permission
from opspilot_api.proposals import service
from opspilot_api.proposals.models import ProposalKind, ProposalStatus

router = APIRouter(prefix="/proposals", tags=["proposals"])

Reader = Annotated[Principal, Depends(require(Permission.PROPOSALS_READ))]
Decider = Annotated[Principal, Depends(require(Permission.PROPOSALS_DECIDE))]


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: ProposalKind
    status: ProposalStatus
    summary: str
    rationale: str
    payload: dict[str, Any]
    requested_by_user_id: uuid.UUID
    decided_by_user_id: uuid.UUID | None
    decided_at: datetime | None
    decision_note: str
    created_at: datetime


class Decision(BaseModel):
    note: str = Field(default="", max_length=500)


@router.get("", response_model=list[ProposalOut])
async def list_proposals(
    _: Reader, db: TenantDB, status_filter: ProposalStatus | None = None
) -> list[ProposalOut]:
    rows = await service.list_proposals(db, status=status_filter)
    return [ProposalOut.model_validate(r) for r in rows]


@router.post("/{proposal_id}/approve", response_model=ProposalOut)
async def approve(
    principal: Decider, db: TenantDB, proposal_id: uuid.UUID, body: Decision
) -> ProposalOut:
    try:
        p = await service.approve(
            db,
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
            decided_by=principal.user_id,
            note=body.note,
        )
    except service.ProposalError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    return ProposalOut.model_validate(p)


@router.post("/{proposal_id}/reject", response_model=ProposalOut)
async def reject(
    principal: Decider, db: TenantDB, proposal_id: uuid.UUID, body: Decision
) -> ProposalOut:
    try:
        p = await service.reject(
            db,
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
            decided_by=principal.user_id,
            note=body.note,
        )
    except service.ProposalError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    return ProposalOut.model_validate(p)
