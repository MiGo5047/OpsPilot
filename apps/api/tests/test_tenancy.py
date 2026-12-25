"""Tenant isolation, checked through the API AND directly against PostgreSQL RLS."""

import uuid
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from opspilot_api.core.db import system_session, tenant_session
from opspilot_api.inventory.models import Product
from opspilot_api.tenancy.models import Tenant


async def _tenant_id(slug: str) -> uuid.UUID:
    async with system_session() as db:
        t = await db.scalar(select(Tenant).where(Tenant.slug == slug))
        assert t is not None
        return t.id


async def test_api_shows_only_own_tenant(client_factory: Any) -> None:
    acme = await client_factory("owner@acme.test")
    skus = {p["sku"] for p in (await acme.get("/inventory/products")).json()}
    assert skus and all(s.startswith("AC-") for s in skus)

    nw = await client_factory("owner@northwind.test")
    nw_product = (await nw.get("/inventory/products")).json()[0]
    # Acme cannot fetch Northwind's product even with its exact id.
    assert (await acme.get(f"/inventory/products/{nw_product['id']}")).status_code == 404


async def test_rls_hides_rows_without_tenant_context() -> None:
    async with system_session() as db:
        assert await db.scalar(select(func.count(Product.id))) == 0


async def test_rls_scopes_raw_sql_to_tenant() -> None:
    acme_id = await _tenant_id("acme")
    async with tenant_session(acme_id) as db:
        # Even a raw query with no WHERE clause only sees this tenant's rows.
        tenants = (
            (await db.execute(text("SELECT DISTINCT tenant_id FROM products"))).scalars().all()
        )
    assert tenants == [acme_id]


async def test_rls_blocks_writing_into_another_tenant() -> None:
    acme_id = await _tenant_id("acme")
    nw_id = await _tenant_id("northwind")
    with pytest.raises(DBAPIError, match="row-level security"):
        async with tenant_session(acme_id) as db:
            db.add(Product(tenant_id=nw_id, sku="EVIL-1", name="Smuggled"))
            await db.flush()


async def test_audit_log_is_append_only() -> None:
    acme_id = await _tenant_id("acme")
    with pytest.raises(DBAPIError, match="permission denied"):
        async with tenant_session(acme_id) as db:
            await db.execute(text("DELETE FROM audit_events"))
