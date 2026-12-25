"""AI guardrails: read-only tools, proposals instead of changes, separation of duties."""

from typing import Any


async def _on_hand(c: Any, sku: str) -> int:
    rows = (await c.get("/inventory/products", params={"search": sku})).json()
    return next(r["quantity_on_hand"] for r in rows if r["sku"] == sku)


async def test_assistant_answers_with_read_tool(client_factory: Any) -> None:
    c = await client_factory("operator@northwind.test")
    r = await c.post("/ai/chat", json={"message": "What is low on stock?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tool_calls"] == ["low_stock_report"]
    assert "NW-1002" in body["answer"]  # drill bits: 6 on hand, reorder point 10
    assert body["proposal_ids"] == []


async def test_ai_creates_proposal_but_never_changes_stock(client_factory: Any) -> None:
    manager = await client_factory("manager@northwind.test")
    before = await _on_hand(manager, "NW-1008")

    r = await manager.post("/ai/chat", json={"message": "Add 10 units of NW-1008"})
    body = r.json()
    assert body["tool_calls"] == ["propose_stock_adjustment"]
    assert len(body["proposal_ids"]) == 1
    proposal_id = body["proposal_ids"][0]
    assert await _on_hand(manager, "NW-1008") == before  # nothing changed yet

    # Separation of duties: the requester cannot approve their own AI proposal.
    r = await manager.post(f"/proposals/{proposal_id}/approve", json={"note": "ok"})
    assert r.status_code == 409
    assert "cannot approve" in r.json()["detail"]

    owner = await client_factory("owner@northwind.test")
    r = await owner.post(f"/proposals/{proposal_id}/approve", json={"note": "Delivery checked"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    assert await _on_hand(owner, "NW-1008") == before + 10

    # It cannot be applied twice.
    r = await owner.post(f"/proposals/{proposal_id}/approve", json={"note": "again"})
    assert r.status_code == 409


async def test_rejected_proposal_changes_nothing(client_factory: Any) -> None:
    op = await client_factory("operator@northwind.test")
    before = await _on_hand(op, "NW-1011")
    pid = (await op.post("/ai/chat", json={"message": "remove 3 NW-1011"})).json()["proposal_ids"][
        0
    ]
    owner = await client_factory("owner@northwind.test")
    r = await owner.post(f"/proposals/{pid}/reject", json={"note": "Not verified"})
    assert r.json()["status"] == "rejected"
    assert await _on_hand(op, "NW-1011") == before


async def test_ai_cannot_propose_for_other_tenant_sku(client_factory: Any) -> None:
    acme = await client_factory("owner@acme.test")
    body = (await acme.post("/ai/chat", json={"message": "Add 5 units of NW-1001"})).json()
    assert body["proposal_ids"] == []
    assert "No product with SKU NW-1001" in body["answer"]


async def test_tool_calls_are_audited(client_factory: Any) -> None:
    op = await client_factory("operator@northwind.test")
    await op.post("/ai/chat", json={"message": "Give me an inventory summary"})
    owner = await client_factory("owner@northwind.test")
    events = (await owner.get("/audit", params={"action": "ai."})).json()
    actions = {e["action"] for e in events}
    assert {"ai.tool_called", "ai.chat"} <= actions


async def test_tool_registry_has_no_write_or_sql_tools() -> None:
    from opspilot_api.ai.gateway import ToolMode, registry

    tools = registry()
    assert all(s.mode in (ToolMode.READ, ToolMode.PROPOSE) for s in tools.values())
    assert not any("sql" in name.lower() for name in tools)
