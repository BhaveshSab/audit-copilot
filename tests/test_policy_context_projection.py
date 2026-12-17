import httpx

from audit_copilot.assetflow import AssetFlow
from audit_copilot.models import ToolArgs


async def test_audit_cycle_scope_and_date_are_projected_as_policy_context():
    def handle(request):
        if request.url.path.endswith("/auth/me"):
            return httpx.Response(200, json={"id": "manager", "role": "ASSET_MANAGER"})
        if request.url.path.endswith("/audits/cycle"):
            return httpx.Response(200, json={
                "status": "OPEN",
                "scopeDepartmentId": "department-finance",
                "jurisdiction": "IN-RJ",
                "startDate": "2026-01-15T00:00:00.000Z",
            })
        if request.url.path.endswith("/items"):
            return httpx.Response(200, json={
                "items": [{"id": "item", "assetId": "asset", "result": "PENDING"}],
                "total": 1,
            })
        raise AssertionError(request.url)

    api = AssetFlow(
        "https://assetflow.test/api",
        "delegated",
        httpx.MockTransport(handle),
    )
    try:
        item = await api.tool("get_audit_item", ToolArgs(cycle_id="cycle", item_id="item"))
        assert item == {
            "id": "item",
            "assetId": "asset",
            "result": "PENDING",
            "department": "department-finance",
            "jurisdiction": "IN-RJ",
            "auditDate": "2026-01-15T00:00:00.000Z",
        }
    finally:
        await api.close()
