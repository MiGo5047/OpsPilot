"""Inventory domain service. The ONLY code path that changes stock levels.

Humans call it through the API; approved AI proposals call it through the
proposal service. The AI layer never calls it directly.
"""

import uuid
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_api.audit.models import record
from opspilot_api.inventory.models import MovementReason, Product, StockMovement
from opspilot_api.inventory.schemas import CategoryValue, InventorySummary, ProductCreate


class InventoryError(Exception):
    """Business rule violation (maps to HTTP 409/422)."""


async def list_products(
    db: AsyncSession, *, search: str | None = None, low_only: bool = False, limit: int = 200
) -> list[Product]:
    stmt = select(Product).order_by(Product.name).limit(min(limit, 500))
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(Product.name.ilike(like) | Product.sku.ilike(like))
    if low_only:
        stmt = stmt.where(Product.quantity_on_hand <= Product.reorder_point)
    return list((await db.scalars(stmt)).all())


async def get_product(db: AsyncSession, product_id: uuid.UUID) -> Product | None:
    return await db.get(Product, product_id)


async def get_product_by_sku(db: AsyncSession, sku: str) -> Product | None:
    return await db.scalar(select(Product).where(Product.sku == sku))


async def create_product(
    db: AsyncSession, *, tenant_id: uuid.UUID, data: ProductCreate, actor_user_id: uuid.UUID | None
) -> Product:
    if await get_product_by_sku(db, data.sku):
        raise InventoryError(f"SKU {data.sku} already exists")
    product = Product(
        tenant_id=tenant_id,
        sku=data.sku,
        name=data.name,
        category=data.category,
        unit=data.unit,
        unit_cost=data.unit_cost,
        reorder_point=data.reorder_point,
        quantity_on_hand=0,
    )
    db.add(product)
    await db.flush()
    await record(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action="product.created",
        target_type="product",
        target_id=product.id,
        details={"sku": data.sku, "name": data.name},
    )
    if data.initial_quantity:
        await record_movement(
            db,
            tenant_id=tenant_id,
            product=product,
            quantity_delta=data.initial_quantity,
            reason=MovementReason.RECEIPT,
            note="Initial quantity",
            actor_user_id=actor_user_id,
        )
    return product


async def record_movement(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    product: Product,
    quantity_delta: int,
    reason: MovementReason,
    note: str = "",
    actor_user_id: uuid.UUID | None = None,
    proposal_id: uuid.UUID | None = None,
    actor_kind: str = "user",
) -> StockMovement:
    # Lock the row so concurrent movements cannot both pass the stock check.
    locked = await db.scalar(
        select(Product)
        .where(Product.id == product.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None:
        raise InventoryError("Product not found")
    new_qty = locked.quantity_on_hand + quantity_delta
    if new_qty < 0:
        raise InventoryError(
            f"Stock for {locked.sku} cannot go below zero "
            f"(on hand {locked.quantity_on_hand}, change {quantity_delta})"
        )
    locked.quantity_on_hand = new_qty
    movement = StockMovement(
        tenant_id=tenant_id,
        product_id=locked.id,
        quantity_delta=quantity_delta,
        reason=reason,
        note=note,
        actor_user_id=actor_user_id,
        proposal_id=proposal_id,
    )
    db.add(movement)
    await db.flush()
    await record(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        actor_kind=actor_kind,
        action="stock.moved",
        target_type="product",
        target_id=locked.id,
        details={
            "sku": locked.sku,
            "delta": quantity_delta,
            "reason": reason.value,
            "new_quantity": new_qty,
            "proposal_id": str(proposal_id) if proposal_id else None,
        },
    )
    return movement


async def apply_import_rows(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    rows: list[dict[str, object]],
    import_job_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> tuple[int, int]:
    """Upsert validated import rows. Quantity, when given, is a stocktake (sets on-hand).

    Writes one StockMovement per changed quantity; the caller writes one audit event
    for the whole import rather than one per row.
    """
    skus = [str(r["sku"]) for r in rows]
    existing = {
        p.sku: p
        for p in (
            await db.scalars(select(Product).where(Product.sku.in_(skus)).with_for_update())
        ).all()
    }
    created = updated = 0
    note = f"Import {import_job_id}"
    for r in rows:
        sku = str(r["sku"])
        product = existing.get(sku)
        if product is None:
            product = Product(
                tenant_id=tenant_id,
                sku=sku,
                name=str(r["name"]),
                category=str(r.get("category") or "General"),
                unit=str(r.get("unit") or "each"),
                unit_cost=Decimal(str(r.get("unit_cost") or "0")).quantize(Decimal("0.01")),
                reorder_point=int(r.get("reorder_point") or 0),  # type: ignore[call-overload]
                quantity_on_hand=0,
            )
            db.add(product)
            await db.flush()
            existing[sku] = product
            created += 1
        else:
            product.name = str(r["name"])
            if r.get("category"):
                product.category = str(r["category"])
            if r.get("unit"):
                product.unit = str(r["unit"])
            if r.get("unit_cost") is not None:
                product.unit_cost = Decimal(str(r["unit_cost"])).quantize(Decimal("0.01"))
            if r.get("reorder_point") is not None:
                product.reorder_point = int(r["reorder_point"])  # type: ignore[call-overload]
            updated += 1
        qty = r.get("quantity")
        if qty is not None:
            delta = int(qty) - product.quantity_on_hand  # type: ignore[call-overload]
            if delta:
                product.quantity_on_hand += delta
                db.add(
                    StockMovement(
                        tenant_id=tenant_id,
                        product_id=product.id,
                        quantity_delta=delta,
                        reason=MovementReason.IMPORT,
                        note=note,
                        actor_user_id=actor_user_id,
                    )
                )
    await db.flush()
    return created, updated


async def list_movements(
    db: AsyncSession, *, product_id: uuid.UUID | None = None, limit: int = 100
) -> list[StockMovement]:
    stmt = select(StockMovement).order_by(StockMovement.created_at.desc()).limit(min(limit, 500))
    if product_id:
        stmt = stmt.where(StockMovement.product_id == product_id)
    return list((await db.scalars(stmt)).all())


async def summary(db: AsyncSession) -> InventorySummary:
    value = Product.unit_cost * Product.quantity_on_hand
    totals = (
        await db.execute(
            select(
                func.count(Product.id),
                func.coalesce(func.sum(Product.quantity_on_hand), 0),
                func.coalesce(func.sum(value), 0),
                func.coalesce(
                    func.sum(case((Product.quantity_on_hand <= Product.reorder_point, 1), else_=0)),
                    0,
                ),
            )
        )
    ).one()
    cats = (
        await db.execute(
            select(Product.category, func.coalesce(func.sum(value), 0), func.count(Product.id))
            .group_by(Product.category)
            .order_by(func.sum(value).desc())
        )
    ).all()
    return InventorySummary(
        product_count=int(totals[0]),
        total_units=int(totals[1]),
        stock_value=Decimal(totals[2]).quantize(Decimal("0.01")),
        low_stock_count=int(totals[3]),
        by_category=[
            CategoryValue(
                category=c, stock_value=Decimal(v).quantize(Decimal("0.01")), product_count=n
            )
            for c, v, n in cats
        ],
    )
