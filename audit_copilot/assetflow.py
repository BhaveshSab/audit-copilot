"""Only fixed API paths. User JWT is delegated, never elevated or persisted."""

import hashlib
import json

import httpx

from .models import ToolArgs, contains_sensitive_text

TOOLS = {
    "get_audit_item": "Read the in-scope audit item and cycle state.",
    "get_asset": "Read only the asset bound to this authorized audit item.",
    "get_allocation_history": "Read bound asset allocation history.",
    "get_transfers": "Read bound asset transfer history.",
    "get_maintenance_history": "Read bound asset maintenance history.",
    "get_activity": "Read bound asset activity history.",
}

# Model egress is a per-tool allow-list. Unrestricted prose, names, emails,
# locations, descriptions, notes, metadata blobs and contact fields are absent.
MODEL_FIELDS_BY_TOOL = {
    "get_audit_item": {
        "id", "assetId", "result", "updatedAt", "auditedAt", "createdAt", "status",
        "department", "jurisdiction", "auditDate",
    },
    "get_asset": {
        "id", "assetId", "assetTag", "status", "condition", "updatedAt", "createdAt",
    },
    "get_allocation_history": {
        "items", "id", "assetId", "status", "allocatedAt", "returnedAt",
        "expectedReturnDate", "holderUserId", "updatedAt",
    },
    "get_transfers": {
        "items", "id", "assetId", "status", "fromAllocationId", "toUserId",
        "requestedAt", "approvedAt", "updatedAt",
    },
    "get_maintenance_history": {
        "items", "id", "assetId", "status", "condition", "requestedAt",
        "completedAt", "resolvedAt", "updatedAt",
    },
    "get_activity": {
        "items", "id", "entityId", "entityType", "action", "status", "result",
        "condition", "createdAt", "updatedAt",
    },
}

class ScopeError(Exception):
    pass


class AssetFlow:
    def __init__(self, url: str, token: str, transport=None):
        self.http = httpx.AsyncClient(
            base_url=url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {token}"},
            timeout=15,
            follow_redirects=False,
            transport=transport,
        )

    async def close(self):
        await self.http.aclose()

    async def request(self, method, path, **kwargs):
        r = await self.http.request(method, path, **kwargs)
        r.raise_for_status()
        if len(r.content) > 1_000_000:
            raise ScopeError("Upstream response exceeds budget")
        return r.json()

    async def me(self):
        return await self.request("GET", "auth/me")

    async def page(self, path, **filters):
        out = []
        for skip in range(0, 1000, 100):
            data = await self.request(
                "GET", path, params={**filters, "take": 100, "skip": skip}
            )
            rows = data["items"]
            out.extend(rows)
            if len(out) >= data["total"]:
                return out
            if not rows:
                raise ScopeError("Incomplete upstream pagination")
        raise ScopeError("History exceeds evidence budget; narrow the audit")

    async def item(self, args: ToolArgs):
        me = await self.me()
        if me["role"] not in {"ADMIN", "ASSET_MANAGER"}:
            raise ScopeError("Manager access required")
        cycle = await self.request("GET", f"audits/{args.cycle_id}")
        if cycle["status"] != "OPEN":
            raise ScopeError("Audit cycle is closed")
        rows = await self.page(f"audits/{args.cycle_id}/items")
        item = next((x for x in rows if x["id"] == args.item_id), None)
        if item is None:
            raise ScopeError("Audit item not found")
        # Carry only explicit policy-scoping metadata into the allow-listed tool result.
        return {
            **item,
            "department": item.get("department") or cycle.get("department") or cycle.get("scopeDepartmentId"),
            "jurisdiction": item.get("jurisdiction") or cycle.get("jurisdiction"),
            "auditDate": item.get("auditDate") or item.get("auditedAt") or cycle.get("auditDate") or cycle.get("startDate"),
        }

    async def tool(self, name: str, args: ToolArgs):
        if name not in TOOLS:
            raise ScopeError("Tool not allowed")
        item = await self.item(args)
        asset_id = item["assetId"]
        if name == "get_audit_item":
            data = item
        elif name == "get_asset":
            data = await self.request("GET", f"assets/{asset_id}")
        elif name == "get_allocation_history":
            data = {"items": (await self.request("GET", f"assets/{asset_id}/history"))["allocations"]}
        elif name == "get_maintenance_history":
            data = {"items": (await self.request("GET", f"assets/{asset_id}/history"))["maintenance"]}
        elif name == "get_transfers":
            data = {"items": await self.page("transfers", assetId=asset_id)}
        else:
            data = {"items": await self.page("activity", entityType="Asset", entityId=asset_id)}
        return project(data, name)

    async def apply(
        self,
        args,
        finding_id,
        expected_updated_at,
        result,
        note,
        evidence_ids,
        policy_ids,
    ):
        return await self.request(
            "POST",
            f"audits/{args.cycle_id}/items/{args.item_id}/copilot-decisions",
            json={
                "idempotencyKey": finding_id,
                "expectedUpdatedAt": expected_updated_at,
                "result": result,
                "notes": note,
                "evidenceRefs": evidence_ids,
                "policyRefs": policy_ids,
            },
        )


def project(value, tool):
    """Project only explicitly approved structured fields for one MCP tool."""
    allowed = MODEL_FIELDS_BY_TOOL.get(tool)
    if allowed is None:
        raise ScopeError("No model egress allow-list for this tool")

    def visit(item):
        if isinstance(item, dict):
            out = {}
            for key, child in item.items():
                if key not in allowed:
                    continue
                projected = visit(child)
                if projected is not None:
                    out[key] = projected
            return out
        if isinstance(item, list):
            if len(item) > 1000:
                raise ScopeError("Evidence array exceeds budget")
            return [entry for child in item if (entry := visit(child)) is not None]
        if isinstance(item, str):
            if len(item) > 256 or contains_sensitive_text(item):
                return None
            return item
        if isinstance(item, (int, float, bool)) or item is None:
            return item
        return None

    return visit(value)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
