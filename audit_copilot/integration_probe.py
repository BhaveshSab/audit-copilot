"""Called ONLY by the disposable integration runner, never production."""

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

import httpx

from .agents import FixtureLLM
from .assetflow import TOOLS, ScopeError
from .mcp_client import gateway
from .models import ToolArgs
from .app import create_app
from .config import Settings
from .models import Clause
from .retrieval import CORPUS, PgRetrieval, local_vector


class FixtureLimits:
    """Single-request limiter stub used only by the disposable no-LLM integration."""

    async def acquire(self, user_id):
        return "isolated-fixture-lease"

    async def release(self, user_id, lease):
        return None


class FixtureEmbedder:
    model = "local-hash-fixture-1536"

    async def embed(self, texts, *, task_type=None):
        return [local_vector(t, 1536) for t in texts]


async def main():
    s = Settings(
        mode="live",
        assetflow_url=os.environ["ASSETFLOW_URL"],
        database_url=os.environ["COPILOT_DATABASE_URL"],
    )
    retriever = PgRetrieval(s.database_url, FixtureEmbedder())
    clauses = [Clause(**c) for c in json.loads(CORPUS.read_text())]
    await retriever.ingest(clauses)
    async with gateway(os.environ["ASSETFLOW_TOKEN"], s) as tools:
        args = ToolArgs(
            cycle_id=os.environ["TEST_CYCLE"], item_id=os.environ["TEST_ITEM"]
        )
        reads = {}
        for tool in TOOLS:
            try:
                reads[tool] = await tools.tool(tool, args)
                assert isinstance(reads[tool], dict)
            except Exception as exc:
                print(f"Integration fixture read failed for tool={tool}: {type(exc).__name__}")
                raise
        audit_item = reads["get_audit_item"]
        assert audit_item.get("id") == args.item_id
        assert audit_item.get("department"), "audit item department projection missing"
        assert audit_item.get("jurisdiction"), "audit item jurisdiction projection missing"
        assert audit_item.get("auditDate"), "audit item audit date projection missing"
        try:
            await tools.tool(
                "get_asset",
                ToolArgs(cycle_id=os.environ["TEST_CYCLE"], item_id="wrong-item"),
            )
        except ScopeError:
            pass
        else:
            raise AssertionError("Cross-item access must be denied")
    hits = await retriever.search(
        "missing asset custody physical presence",
        policy_context={"department": "ALL", "jurisdiction": "ALL", "audit_date": "2026-01-01"},
    )
    assert hits and len(hits) == 5
    with tempfile.TemporaryDirectory() as tmp:
        from dataclasses import replace

        app = create_app(
            replace(s, state_path=str(Path(tmp) / "findings.db")),
            llm_factory=FixtureLLM,
            retrieval=retriever,
            limits=FixtureLimits(),
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://copilot.test",
            headers={"Authorization": "Bearer " + os.environ["ASSETFLOW_TOKEN"]},
        ) as c:
            response = await c.post(
                "/api/investigations",
                json={
                    "cycle_id": os.environ["TEST_CYCLE"],
                    "item_id": os.environ["TEST_ITEM"],
                    "question": "A MISSING observation requires investigation of allocation, transfer and return history",
                },
            )
            assert response.status_code == 201, response.text
            row = response.json()
            refusal_reason = row["payload"]["finding"].get("refusal_reason")
            assert row["state"] == "AWAITING_REVIEW", (
                "expected reviewable fixture proposal",
                row["state"],
                refusal_reason,
            )
            args = {
                "action": "approve",
                "note": "Human verified absence during isolated test; investigate custody.",
            }
            first = await c.post(f"/api/findings/{row['id']}/review", json=args)
            assert first.status_code == 200, first.text
            assert first.json()["state"] == "APPLIED"
            again = await c.post(f"/api/findings/{row['id']}/review", json=args)
            assert (
                again.status_code == 200
                and again.json()["receipt"] == first.json()["receipt"]
            )
            refused = await c.post(
                "/api/investigations",
                json={
                    "cycle_id": os.environ["TEST_CYCLE"],
                    "item_id": os.environ["TEST_ITEM"],
                    "question": "zyxwvutsrqponmlkjihg",
                },
            )
            assert refused.status_code == 201, refused.text
            refused_row = refused.json()
            assert (
                refused_row["state"] == "REFUSED"
                and refused_row["payload"]["finding"]["refusal_reason"]
                == "low_relevance"
            )
            print(
                "PASS: investigation, grounded citations, refusal, human application and retry against real API/database"
            )


if __name__ == "__main__":
    # psycopg async requires a selector loop; Windows defaults to Proactor.
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
