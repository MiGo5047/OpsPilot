"""Seed demo data for local development: two tenants, users in each role, products."""

from decimal import Decimal

from sqlalchemy import select

from opspilot_api.core import aio
from opspilot_api.core.db import system_session, tenant_session
from opspilot_api.inventory.schemas import ProductCreate
from opspilot_api.inventory.service import create_product
from opspilot_api.tenancy.models import Membership, Role, Tenant, User

TENANTS = {
    "northwind": (
        "Northwind Supplies",
        [
            ("owner@northwind.test", "Asha Owner", Role.OWNER),
            ("manager@northwind.test", "Ravi Manager", Role.MANAGER),
            ("operator@northwind.test", "Mei Operator", Role.OPERATOR),
            ("viewer@northwind.test", "Sam Viewer", Role.VIEWER),
        ],
        [
            ("NW-1001", "Cordless drill 18V", "Tools", "each", "64.00", 5, 12),
            ("NW-1002", "Drill bit set (20 pc)", "Tools", "set", "11.50", 10, 6),
            ("NW-1003", "Safety goggles", "Safety", "each", "3.20", 25, 140),
            ("NW-1004", "Nitrile gloves (box 100)", "Safety", "box", "7.90", 20, 14),
            ("NW-1005", "Hi-vis vest", "Safety", "each", "4.40", 15, 31),
            ("NW-1006", "Copper cable 2.5mm", "Electrical", "m", "0.85", 200, 120),
            ("NW-1007", "Cable ties (pack 200)", "Electrical", "pack", "2.10", 30, 75),
            ("NW-1008", "LED work light", "Electrical", "each", "18.00", 6, 4),
            ("NW-1009", "Wood screws 4x40 (box)", "Fasteners", "box", "5.60", 40, 210),
            ("NW-1010", "Wall plugs 6mm (bag)", "Fasteners", "bag", "1.90", 50, 38),
            ("NW-1011", "Duct tape 50m", "Supplies", "roll", "6.30", 12, 9),
            ("NW-1012", "Shop towels (roll)", "Supplies", "roll", "3.75", 20, 64),
        ],
    ),
    "acme": (
        "Acme Retail",
        [("owner@acme.test", "Lena Acme", Role.OWNER)],
        [
            ("AC-1", "Espresso beans 1kg", "Coffee", "bag", "14.00", 10, 22),
            ("AC-2", "Paper cups 12oz (100)", "Packaging", "sleeve", "6.50", 15, 9),
        ],
    ),
}


async def seed() -> None:
    for slug, (name, users, products) in TENANTS.items():
        async with system_session() as db:
            tenant = await db.scalar(select(Tenant).where(Tenant.slug == slug))
            if tenant:
                print(f"skip {name}: already seeded")
                continue
            tenant = Tenant(name=name, slug=slug)
            db.add(tenant)
            await db.flush()
            owner_id = None
            for email, display, role in users:
                user = User(
                    oidc_issuer="local-dev",
                    oidc_subject=f"invited:{email}",
                    email=email,
                    display_name=display,
                )
                db.add(user)
                await db.flush()
                db.add(Membership(user_id=user.id, tenant_id=tenant.id, role=role))
                owner_id = owner_id or user.id
            tenant_id = tenant.id

        async with tenant_session(tenant_id) as db:
            for sku, pname, cat, unit, cost, reorder, qty in products:
                await create_product(
                    db,
                    tenant_id=tenant_id,
                    data=ProductCreate(
                        sku=sku,
                        name=pname,
                        category=cat,
                        unit=unit,
                        unit_cost=Decimal(cost),
                        reorder_point=reorder,
                        initial_quantity=qty,
                    ),
                    actor_user_id=owner_id,
                )
        print(f"seeded {name}: {len(users)} users, {len(products)} products")


def main() -> None:
    aio.run(seed())


if __name__ == "__main__":
    main()
