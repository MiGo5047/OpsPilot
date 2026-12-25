import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from opspilot_api.auth.deps import Principal, TenantDB, require
from opspilot_api.auth.permissions import Permission
from opspilot_api.inventory import service
from opspilot_api.inventory.schemas import (
    InventorySummary,
    MovementCreate,
    MovementOut,
    ProductCreate,
    ProductOut,
)

router = APIRouter(prefix="/inventory", tags=["inventory"])

Reader = Annotated[Principal, Depends(require(Permission.INVENTORY_READ))]
Writer = Annotated[Principal, Depends(require(Permission.INVENTORY_WRITE))]


@router.get("/products", response_model=list[ProductOut])
async def list_products(
    _: Reader,
    db: TenantDB,
    search: Annotated[str | None, Query(max_length=100)] = None,
    low_only: bool = False,
) -> list[ProductOut]:
    rows = await service.list_products(db, search=search, low_only=low_only)
    return [ProductOut.model_validate(r) for r in rows]


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(principal: Writer, db: TenantDB, body: ProductCreate) -> ProductOut:
    try:
        product = await service.create_product(
            db, tenant_id=principal.tenant_id, data=body, actor_user_id=principal.user_id
        )
    except service.InventoryError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    await db.refresh(product)
    return ProductOut.model_validate(product)


@router.get("/products/{product_id}", response_model=ProductOut)
async def get_product(_: Reader, db: TenantDB, product_id: uuid.UUID) -> ProductOut:
    product = await service.get_product(db, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return ProductOut.model_validate(product)


@router.post(
    "/products/{product_id}/movements",
    response_model=MovementOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_movement(
    principal: Writer, db: TenantDB, product_id: uuid.UUID, body: MovementCreate
) -> MovementOut:
    product = await service.get_product(db, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    try:
        movement = await service.record_movement(
            db,
            tenant_id=principal.tenant_id,
            product=product,
            quantity_delta=body.quantity_delta,
            reason=body.reason,
            note=body.note,
            actor_user_id=principal.user_id,
        )
    except service.InventoryError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    return MovementOut.model_validate(movement)


@router.get("/movements", response_model=list[MovementOut])
async def list_movements(
    _: Reader, db: TenantDB, product_id: uuid.UUID | None = None
) -> list[MovementOut]:
    rows = await service.list_movements(db, product_id=product_id)
    return [MovementOut.model_validate(r) for r in rows]


@router.get("/summary", response_model=InventorySummary)
async def get_summary(_: Reader, db: TenantDB) -> InventorySummary:
    return await service.summary(db)
