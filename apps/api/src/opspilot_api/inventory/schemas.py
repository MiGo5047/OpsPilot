import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from opspilot_api.inventory.models import MovementReason


class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="General", max_length=100)
    unit: str = Field(default="each", max_length=20)
    unit_cost: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    reorder_point: int = Field(default=0, ge=0)
    initial_quantity: int = Field(default=0, ge=0)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    name: str
    category: str
    unit: str
    unit_cost: Decimal
    reorder_point: int
    quantity_on_hand: int
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_low(self) -> bool:
        return self.quantity_on_hand <= self.reorder_point


class MovementCreate(BaseModel):
    quantity_delta: int = Field(ge=-1_000_000, le=1_000_000)
    reason: MovementReason
    note: str = Field(default="", max_length=500)

    @field_validator("quantity_delta")
    @classmethod
    def _non_zero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("quantity_delta must not be zero")
        return v


class MovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    quantity_delta: int
    reason: MovementReason
    note: str
    actor_user_id: uuid.UUID | None
    proposal_id: uuid.UUID | None
    created_at: datetime


class CategoryValue(BaseModel):
    category: str
    stock_value: Decimal
    product_count: int


class InventorySummary(BaseModel):
    product_count: int
    total_units: int
    stock_value: Decimal
    low_stock_count: int
    by_category: list[CategoryValue]
