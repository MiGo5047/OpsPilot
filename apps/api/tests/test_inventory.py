from typing import Any


async def test_create_product_and_move_stock(client_factory: Any) -> None:
    c = await client_factory("operator@northwind.test")
    r = await c.post(
        "/inventory/products",
        json={
            "sku": "T-100",
            "name": "Test hammer",
            "unit_cost": "9.99",
            "reorder_point": 2,
            "initial_quantity": 5,
        },
    )
    assert r.status_code == 201, r.text
    product = r.json()
    assert product["quantity_on_hand"] == 5

    r = await c.post(
        f"/inventory/products/{product['id']}/movements",
        json={"quantity_delta": -4, "reason": "sale", "note": "Counter sale"},
    )
    assert r.status_code == 201
    after = (await c.get(f"/inventory/products/{product['id']}")).json()
    assert after["quantity_on_hand"] == 1
    assert after["is_low"] is True


async def test_stock_cannot_go_negative(client_factory: Any) -> None:
    c = await client_factory("operator@northwind.test")
    product = (
        await c.post(
            "/inventory/products", json={"sku": "T-101", "name": "Few", "initial_quantity": 1}
        )
    ).json()
    r = await c.post(
        f"/inventory/products/{product['id']}/movements",
        json={"quantity_delta": -2, "reason": "sale"},
    )
    assert r.status_code == 409
    assert "below zero" in r.json()["detail"]


async def test_duplicate_sku_rejected(client_factory: Any) -> None:
    c = await client_factory("operator@northwind.test")
    r = await c.post("/inventory/products", json={"sku": "NW-1001", "name": "Dup"})
    assert r.status_code == 409


async def test_summary(client_factory: Any) -> None:
    c = await client_factory("viewer@northwind.test")
    s = (await c.get("/inventory/summary")).json()
    assert s["product_count"] >= 12
    assert s["low_stock_count"] >= 1
    assert any(cat["category"] == "Tools" for cat in s["by_category"])
