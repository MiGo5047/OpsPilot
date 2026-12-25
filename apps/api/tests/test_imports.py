from typing import Any

from opspilot_api.imports.processing import parse_and_validate

CSV = b"""SKU,Name,Category,Unit,Unit Cost,Reorder Point,Quantity
IMP-1,Imported cable reel,Electrical,each,12.50,3,8
IMP-2,Imported glue,Supplies,tube,abc,2,4
NW-1003,Safety goggles,Safety,each,3.20,25,150
,Missing sku,Misc,each,1,1,1
"""


def test_validation_flags_bad_rows() -> None:
    r = parse_and_validate(CSV)
    assert r.rows_total == 4
    assert r.valid["sku"].to_list() == ["IMP-1", "NW-1003"]
    problems = {e["line"]: e["problems"] for e in r.errors}
    assert problems == {3: ["unit_cost is not a number"], 5: ["sku is required"]}


async def test_upload_processes_in_background(client_factory: Any) -> None:
    c = await client_factory("operator@northwind.test")
    r = await c.post("/imports", files={"file": ("stock.csv", CSV, "text/csv")})
    assert r.status_code == 202, r.text
    job_id = r.json()["id"]

    job = (await c.get(f"/imports/{job_id}")).json()
    assert job["status"] == "completed", job
    assert (job["rows_created"], job["rows_updated"], job["rows_rejected"]) == (1, 1, 2)
    assert job["profile"]["rows"] == 2

    goggles = (await c.get("/inventory/products", params={"search": "NW-1003"})).json()[0]
    assert goggles["quantity_on_hand"] == 150  # quantity is a stocktake


async def test_rejects_non_csv(client_factory: Any) -> None:
    c = await client_factory("operator@northwind.test")
    r = await c.post("/imports", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 415


async def test_viewer_cannot_import(client_factory: Any) -> None:
    c = await client_factory("viewer@northwind.test")
    r = await c.post("/imports", files={"file": ("stock.csv", CSV, "text/csv")})
    assert r.status_code == 403
