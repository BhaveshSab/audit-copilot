import pytest
from audit_copilot import mcp_server
from audit_copilot.assetflow import TOOLS, ScopeError
from audit_copilot.config import Settings
from audit_copilot.mcp_client import gateway
from audit_copilot.models import ToolArgs
from audit_copilot.retrieval import DemoRetrieval, local_vector, rrf


async def test_retrieval_and_exact_ids():
    r = DemoRetrieval()
    assert len(r.clauses) == 65
    assert sum(not c.active for c in r.clauses.values()) == 5
    context = {"department": "finance", "jurisdiction": "IN-RJ", "audit_date": "2026-01-01"}
    hits = await r.search("duplicate asset tags identity verification", policy_context=context)
    assert any(c.id.startswith("AF-06.") for c in hits)
    assert await r.search("zyxwvutsrqponmlkjihg", policy_context=context) == []
    assert all(c.active for c in await r.search("obsolete archive staleversion01 only", policy_context=context))


def test_rrf():
    assert rrf(["a", "b"], ["b", "c"], 2) == ["b", "a"]
    assert local_vector("audit missing") == local_vector("audit missing")


async def test_live_mcp_read_does_not_require_redis(monkeypatch):
    monkeypatch.setenv("COPILOT_MODE", "live")
    monkeypatch.setenv("ASSETFLOW_URL", "https://assetflow.example/api")
    monkeypatch.setenv("ASSETFLOW_TOKEN", "delegated")
    monkeypatch.delenv("COPILOT_REDIS_URL", raising=False)

    class FakeAssetFlow:
        def __init__(self, url, token):
            assert url == "https://assetflow.example/api"
            assert token == "delegated"

        async def tool(self, name, args):
            assert name == "get_audit_item"
            return {"id": args.item_id, "department": "department", "jurisdiction": "IN-RJ", "auditDate": "2026-01-01"}

        async def close(self):
            return None

    monkeypatch.setattr(mcp_server, "AssetFlow", FakeAssetFlow)
    result = await mcp_server.read("get_audit_item", "cycle", "item")
    assert result["id"] == "item"
    assert result["jurisdiction"] == "IN-RJ"


async def test_official_mcp_stdio_roundtrip():
    async with gateway("", Settings()) as tools:
        listing = await tools.session.list_tools()
        assert {t.name for t in listing.tools} == set(TOOLS)
        args = ToolArgs(cycle_id="demo-cycle", item_id="demo-item")
        for name in TOOLS:
            assert isinstance(await tools.tool(name, args), dict)
        with pytest.raises(ScopeError):
            await tools.tool(
                "get_asset", ToolArgs(cycle_id="other", item_id="demo-item")
            )
