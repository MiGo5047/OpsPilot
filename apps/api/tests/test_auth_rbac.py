from typing import Any


async def test_requires_login(client_factory: Any) -> None:
    c = await client_factory()
    assert (await c.get("/inventory/products")).status_code == 401
    assert (await c.get("/auth/me")).status_code == 401


async def test_dev_login_and_me(client_factory: Any) -> None:
    c = await client_factory()
    me = await c.login("manager@northwind.test")
    assert me["tenant_name"] == "Northwind Supplies"
    assert me["role"] == "manager"
    assert "proposals:decide" in me["permissions"]


async def test_unknown_user_cannot_log_in(client_factory: Any) -> None:
    c = await client_factory()
    r = await c.http.post("/auth/dev-login", json={"email": "nobody@example.com"})
    assert r.status_code == 401


async def test_csrf_required_for_writes(client_factory: Any) -> None:
    c = await client_factory("operator@northwind.test")
    body = {"sku": "CSRF-1", "name": "No token"}
    r = await c.http.post("/inventory/products", json=body)  # no x-csrf-token header
    assert r.status_code == 403
    r = await c.http.post("/inventory/products", json=body, headers={"x-csrf-token": "wrong"})
    assert r.status_code == 403


async def test_logout_ends_session(client_factory: Any) -> None:
    c = await client_factory("viewer@northwind.test")
    assert (await c.post("/auth/logout")).status_code == 204
    assert (await c.get("/auth/me")).status_code == 401


async def test_viewer_is_read_only(client_factory: Any) -> None:
    c = await client_factory("viewer@northwind.test")
    assert (await c.get("/inventory/products")).status_code == 200
    r = await c.post("/inventory/products", json={"sku": "V-1", "name": "Nope"})
    assert r.status_code == 403
    assert (await c.post("/ai/chat", json={"message": "hi"})).status_code == 403
    assert (await c.get("/audit")).status_code == 403


async def test_operator_cannot_read_audit_or_decide(client_factory: Any) -> None:
    c = await client_factory("operator@northwind.test")
    assert (await c.get("/audit")).status_code == 403
    r = await c.post("/proposals/00000000-0000-0000-0000-000000000000/approve", json={"note": ""})
    assert r.status_code == 403
