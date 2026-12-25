"""The complete list of tools the assistant can use. Read tools and one propose tool."""

from typing import Any, Literal

from pydantic_ai import RunContext

from opspilot_api.ai.gateway import ToolContext, ToolMode, gateway_tool
from opspilot_api.auth.permissions import Permission
from opspilot_api.core.db import tenant_session
from opspilot_api.inventory import service as inventory
from opspilot_api.inventory.models import MovementReason
from opspilot_api.proposals import service as proposals


def _product_row(p: Any) -> dict[str, Any]:
    return {
        "sku": p.sku,
        "name": p.name,
        "category": p.category,
        "on_hand": p.quantity_on_hand,
        "reorder_point": p.reorder_point,
        "unit": p.unit,
        "unit_cost": str(p.unit_cost),
    }


@gateway_tool(Permission.INVENTORY_READ, ToolMode.READ)
async def search_products(ctx: RunContext[ToolContext], query: str) -> list[dict[str, Any]]:
    """Find products whose name or SKU contains the query text. Returns at most 25."""
    async with tenant_session(ctx.deps.principal.tenant_id) as db:
        rows = await inventory.list_products(db, search=query[:100], limit=25)
        return [_product_row(p) for p in rows]


@gateway_tool(Permission.INVENTORY_READ, ToolMode.READ)
async def low_stock_report(ctx: RunContext[ToolContext]) -> list[dict[str, Any]]:
    """List products at or below their reorder point, with suggested reorder quantity."""
    async with tenant_session(ctx.deps.principal.tenant_id) as db:
        rows = await inventory.list_products(db, low_only=True, limit=50)
        return [
            {
                **_product_row(p),
                "suggested_reorder": max(p.reorder_point * 2 - p.quantity_on_hand, 1),
            }
            for p in rows
        ]


@gateway_tool(Permission.INVENTORY_READ, ToolMode.READ)
async def inventory_summary(ctx: RunContext[ToolContext]) -> dict[str, Any]:
    """Totals: product count, units, stock value and value by category."""
    async with tenant_session(ctx.deps.principal.tenant_id) as db:
        return (await inventory.summary(db)).model_dump(mode="json")


@gateway_tool(Permission.INVENTORY_READ, ToolMode.READ)
async def recent_movements(ctx: RunContext[ToolContext], sku: str) -> list[dict[str, Any]]:
    """The 20 most recent stock movements for one SKU."""
    async with tenant_session(ctx.deps.principal.tenant_id) as db:
        product = await inventory.get_product_by_sku(db, sku)
        if product is None:
            return [{"error": f"No product with SKU {sku}"}]
        rows = await inventory.list_movements(db, product_id=product.id, limit=20)
        return [
            {
                "delta": m.quantity_delta,
                "reason": m.reason.value,
                "note": m.note,
                "at": m.created_at.isoformat(),
            }
            for m in rows
        ]


@gateway_tool(Permission.INVENTORY_WRITE, ToolMode.PROPOSE)
async def propose_stock_adjustment(
    ctx: RunContext[ToolContext],
    sku: str,
    quantity_delta: int,
    reason: Literal["receipt", "sale", "adjustment"],
    rationale: str,
) -> dict[str, Any]:
    """Create a PENDING proposal to change stock for one SKU. This does NOT change stock.

    A manager must approve it before anything happens. Use a positive quantity_delta
    to add stock and a negative one to remove it. Explain why in the rationale.
    """
    principal = ctx.deps.principal
    try:
        async with tenant_session(principal.tenant_id) as db:
            p = await proposals.propose_stock_adjustment(
                db,
                tenant_id=principal.tenant_id,
                requested_by=principal.user_id,
                sku=sku,
                quantity_delta=quantity_delta,
                reason=MovementReason(reason),
                rationale=rationale,
            )
            ctx.deps.created_proposal_ids.append(p.id)
            return {"proposal_id": str(p.id), "status": "pending_approval", "summary": p.summary}
    except (proposals.ProposalError, ValueError) as e:
        return {"error": str(e)}
