"""Bounded synthetic live smoke with a hard shared Redis USD cap.

Scope: retrieval against the synthetic policy corpus, one synthetic single-agent
investigation, and deterministic refusal checks. This is NOT a full evaluation
or real-auditor validation. Requires explicit --allow-live-calls.
"""

import argparse
import asyncio
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import check_live_readiness as readiness  # noqa: E402
from audit_copilot.agents import investigate_single  # noqa: E402
from audit_copilot.config import Settings  # noqa: E402
from audit_copilot.demo import DemoAssetFlow  # noqa: E402
from audit_copilot.limits import RedisLimits  # noqa: E402
from audit_copilot.models import Investigate  # noqa: E402
from audit_copilot.providers import LLM  # noqa: E402
from audit_copilot.retrieval import PgRetrieval, make_embedder  # noqa: E402


POLICY_CONTEXT = {
    "department": "finance",
    "jurisdiction": "IN-RJ",
    "audit_date": "2026-01-01",
}
INVESTIGATION_QUESTION = (
    "approved transfer custody evidence effective dates physical presence"
)
RETRIEVAL_QUERY = INVESTIGATION_QUESTION


class SmokeFailed(Exception):
    def __init__(self, result):
        super().__init__("Live smoke step failed")
        self.result = result


class MissingPolicyContextGateway(DemoAssetFlow):
    async def tool(self, name, args):
        data = await super().tool(name, args)
        if name == "get_audit_item":
            data = {
                key: value
                for key, value in data.items()
                if key not in {"department", "jurisdiction", "auditDate"}
            }
        return data


class EmptyEvidenceGateway(DemoAssetFlow):
    async def tool(self, name, args):
        return {"items": []} if name in {"get_allocation_history", "get_activity"} else {}


def _redact(value):
    text = str(value)
    for name in (
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "COPILOT_DATABASE_URL",
        "COPILOT_REDIS_URL",
    ):
        secret = os.getenv(name, "")
        if secret:
            text = text.replace(secret, "[redacted]")
    return text[:300]


def safe_error(exc):
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, httpx.TimeoutException):
        return "Provider request timed out"
    return _redact(exc)


def spend_key(prefix):
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"{prefix}:spend:{day}"


async def read_spend(client, prefix):
    value = await client.get(spend_key(prefix))
    return int(value or 0)


def compact_investigation(result):
    finding = result["finding"]
    return {
        "states": result["states"],
        "refused": finding["refused"],
        "refusal_reason": finding["refusal_reason"],
        "category": finding["category"],
        "result": finding["result"],
        "confidence": finding["confidence"],
        "evidence_count": len(result["evidence"]),
        "evidence_ids": [row["id"] for row in result["evidence"]],
        "evidence_tools": [row["tool"] for row in result["evidence"]],
        "clause_ids": [row["id"] for row in result["clauses"]],
        "clause_relevance": [
            {"id": row["id"], "relevance": row["relevance"]}
            for row in result["clauses"]
        ],
        "policy_refs": [
            {"clause_id": row["clause_id"], "quote": row["quote"]}
            for row in finding["policy_refs"]
        ],
        "claims": [
            {
                "text": claim["text"],
                "support_status": claim["support_status"],
                "support_reasons": claim["support_reasons"],
                "citations": claim["citations"],
            }
            for claim in finding.get("claims", [])
        ],
        "retrieval_diagnostics": result.get("retrieval_diagnostics"),
        "conflicts": result.get("conflicts"),
        "evidence_report": result.get("evidence_report"),
        "policy_report": result.get("policy_report"),
        "discrepancy_analysis": result.get("discrepancy_analysis"),
        "review_packet": result.get("review_packet"),
    }


async def run(args):
    if not args.allow_live_calls:
        raise ValueError("Explicit --allow-live-calls is required")
    env_file = args.env_file
    if env_file:
        if not env_file.exists():
            raise ValueError("env file not found")
        readiness.load_env_file(env_file)

    s = Settings.env()
    if s.mode != "live":
        raise ValueError("COPILOT_MODE must be live")
    if s.provider != "gemini":
        raise ValueError("This smoke only permits the Gemini provider")
    embedding_provider = s.embedding_provider or s.provider
    if embedding_provider != "gemini":
        raise ValueError("This smoke only permits the Gemini embedding provider")
    if s.fallback:
        raise ValueError("LLM_FALLBACK must be empty; OpenAI fallback is forbidden")
    if s.agent_mode != "single":
        raise ValueError("Single-agent mode must remain the default")
    if not math.isfinite(s.daily_spend_cap_usd) or s.daily_spend_cap_usd < 0:
        raise ValueError(
            "Daily spend cap must be 0 (disabled) or a positive finite USD amount"
        )

    prices_ok, prices_detail = readiness.check_prices(s)
    if not prices_ok:
        raise ValueError(f"Price check failed: {prices_detail}")
    db_ok, db_detail = readiness.check_database(s.database_url, s.embedding_dim)
    if not db_ok:
        raise ValueError(f"Database check failed: {db_detail}")
    provider_ok, provider_detail = await readiness.check_provider(s)
    if not provider_ok:
        raise ValueError(f"Chat model check failed: {provider_detail}")
    embedder_model = s.embedding_model or "gemini-embedding-001"
    embedding_ok, embedding_detail = await readiness.check_embedding_provider(
        s, model=embedder_model
    )
    if not embedding_ok:
        raise ValueError(f"Embedding model check failed: {embedding_detail}")

    from redis.asyncio import Redis

    client = Redis.from_url(s.redis_url, decode_responses=True, socket_timeout=15)
    prefix = "audit-copilot"
    started_at = datetime.now(timezone.utc).isoformat()
    result = {
        "status": "running",
        "claim_scope": "SYNTHETIC LIVE SMOKE; NOT REAL AUDITOR VALIDATION OR FULL EVALUATION",
        "started_at": started_at,
        "provider": s.provider,
        "chat_model": s.gemini_model,
        "embedding_provider": embedding_provider,
        "embedding_model": embedder_model,
        "embedding_dim": s.embedding_dim,
        "agent_mode": s.agent_mode,
        "relevance_threshold": s.relevance_threshold,
        "database_check": db_detail,
        "price_check": prices_detail,
        "steps": [],
        "investigation": None,
        "refusal_checks": [],
        "spend": None,
    }
    limiter = embedder = llm = None
    try:
        if not await client.ping():
            raise ValueError("Redis ping failed")
        limiter = RedisLimits(
            client, daily_spend_cap_usd=s.daily_spend_cap_usd, prefix=prefix
        )
        spend_before = await read_spend(client, prefix)
        embedder = make_embedder(s, spend_limiter=limiter)
        retriever = PgRetrieval(s.database_url, embedder)
        llm = LLM(s, spend_limiter=limiter)
        overall_started = time.monotonic()

        async def step(name, operation):
            step_start = time.monotonic()
            spend_start = await read_spend(client, prefix)
            embed_start = len(embedder.usage)
            llm_start = len(llm.budget.usage)
            try:
                value = await operation()
            except Exception as exc:
                result["steps"].append(
                    {
                        "name": name,
                        "status": "error",
                        "seconds": time.monotonic() - step_start,
                        "error_type": type(exc).__name__,
                        "safe_error": safe_error(exc),
                        "redis_spend_delta_usd": (
                            await read_spend(client, prefix) - spend_start
                        )
                        / 1_000_000,
                        "embedding_calls": len(embedder.usage) - embed_start,
                        "generation_calls": len(llm.budget.usage) - llm_start,
                    }
                )
                result["status"] = "failed"
                result["error_step"] = name
                result["error_type"] = type(exc).__name__
                result["safe_error"] = safe_error(exc)
                result["finished_at"] = datetime.now(timezone.utc).isoformat()
                raise SmokeFailed(result) from exc
            spend_end = await read_spend(client, prefix)
            if limiter.daily_cap_micro_usd and spend_end > limiter.daily_cap_micro_usd:
                raise RuntimeError("Daily provider spend cap exceeded")
            entry = {
                "name": name,
                "status": "ok",
                "seconds": time.monotonic() - step_start,
                "redis_spend_delta_usd": (spend_end - spend_start) / 1_000_000,
                "embedding_calls": len(embedder.usage) - embed_start,
                "generation_calls": len(llm.budget.usage) - llm_start,
                "embedding_usage": embedder.usage[embed_start:],
                "generation_usage": llm.budget.usage[llm_start:],
            }
            result["steps"].append(entry)
            return value

        async def retrieval_step():
            hits, diagnostics = await retriever.search_with_diagnostics(
                RETRIEVAL_QUERY, policy_context=POLICY_CONTEXT
            )
            record = {
                "query": RETRIEVAL_QUERY,
                "policy_context": POLICY_CONTEXT,
                "hits": [
                    {
                        "id": hit.id,
                        "title": hit.title,
                        "relevance": hit.relevance,
                    }
                    for hit in hits
                ],
                "diagnostics": diagnostics,
            }
            result["retrieval"] = record
            if not hits:
                raise RuntimeError("Retrieval returned no clauses")
            if not any(hit.relevance >= s.relevance_threshold for hit in hits):
                raise RuntimeError("No retrieved clause met the relevance threshold")
            return record

        async def investigation_step():
            args_obj = Investigate(
                cycle_id="demo-cycle",
                item_id="demo-item",
                question=INVESTIGATION_QUESTION,
            )
            output = await investigate_single(
                args_obj,
                DemoAssetFlow(),
                retriever,
                llm,
                seconds=s.max_seconds,
                relevance_threshold=s.relevance_threshold,
            )
            record = compact_investigation(output)
            result["investigation"] = record
            if llm.budget.calls == 0:
                raise RuntimeError(
                    "Investigation was refused before a live generation call"
                )
            return record

        async def refusal_step(label, question, gateway, expected_reason):
            args_obj = Investigate(
                cycle_id="demo-cycle", item_id="demo-item", question=question
            )
            before_calls = llm.budget.calls
            output = await investigate_single(
                args_obj,
                gateway,
                retriever,
                llm,
                seconds=s.max_seconds,
                relevance_threshold=s.relevance_threshold,
            )
            finding = output["finding"]
            record = {
                "label": label,
                "question": question,
                "expected_reason": expected_reason,
                "refused": finding["refused"],
                "refusal_reason": finding["refusal_reason"],
                "model_calls": llm.budget.calls - before_calls,
                "states": output["states"],
            }
            result["refusal_checks"].append(record)
            if (
                finding["refused"] is not True
                or finding["refusal_reason"] != expected_reason
            ):
                raise RuntimeError(f"Refusal check {label} did not fail closed")
            return record

        await step("retrieval", retrieval_step)
        await step("investigation", investigation_step)
        await step(
            "refusal_low_relevance",
            lambda: refusal_step(
                "low_relevance",
                "zyxwvutsrqponmlkjihg",
                DemoAssetFlow(),
                "low_relevance",
            ),
        )
        await step(
            "refusal_missing_policy_context",
            lambda: refusal_step(
                "missing_policy_context",
                INVESTIGATION_QUESTION,
                MissingPolicyContextGateway(),
                "missing_policy_context",
            ),
        )
        await step(
            "refusal_empty_evidence",
            lambda: refusal_step(
                "empty_evidence",
                INVESTIGATION_QUESTION,
                EmptyEvidenceGateway(),
                "empty_evidence",
            ),
        )
        spend_after = await read_spend(client, prefix)
        if limiter.daily_cap_micro_usd and spend_after > limiter.daily_cap_micro_usd:
            raise RuntimeError("Daily provider spend cap exceeded")
        result["status"] = "success"
        result["seconds"] = time.monotonic() - overall_started
        result["spend"] = {
            "cap_usd": s.daily_spend_cap_usd,
            "redis_spend_before_usd": spend_before / 1_000_000,
            "redis_spend_after_usd": spend_after / 1_000_000,
            "redis_spend_delta_usd": (spend_after - spend_before) / 1_000_000,
            "accounting": (
                "Conservative paid-rate reservation; embedding usage is charged at the "
                "full reservation when the API returns no token count. Free-tier billing "
                "is operator-confirmed and is not queried by this script."
            ),
        }
        result["embedding_usage"] = embedder.usage
        result["generation_usage"] = llm.budget.usage
        result["finished_at"] = datetime.now(timezone.utc).isoformat()
        return result, spend_before
    finally:
        await client.aclose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live-calls", action="store_true")
    parser.add_argument(
        "--env-file",
        type=Path,
        default=ROOT / ".env" if (ROOT / ".env").exists() else None,
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "artifacts" / "live-smoke.json"
    )
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        result, spend_before = asyncio.run(run(args))
        exit_code = 0 if result["status"] == "success" else 1
    except SmokeFailed as exc:
        result = exc.result
        spend_before = None
        exit_code = 1
    except Exception as exc:
        result = {
            "status": "failed",
            "claim_scope": "SYNTHETIC LIVE SMOKE; NOT REAL AUDITOR VALIDATION OR FULL EVALUATION",
            "error_type": type(exc).__name__,
            "safe_error": safe_error(exc),
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }
        spend_before = None
        exit_code = 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, default=str) + "\n")
    summary = {
        "status": result["status"],
        "claim_scope": result["claim_scope"],
        "provider": result.get("provider"),
        "chat_model": result.get("chat_model"),
        "embedding_model": result.get("embedding_model"),
        "error_step": result.get("error_step"),
        "seconds": result.get("seconds"),
        "redis_spend_before_usd": (
            result.get("spend", {}).get("redis_spend_before_usd")
            if isinstance(result.get("spend"), dict)
            else (spend_before / 1_000_000 if spend_before is not None else None)
        ),
        "redis_spend_after_usd": (
            result.get("spend", {}).get("redis_spend_after_usd")
            if isinstance(result.get("spend"), dict)
            else None
        ),
        "cap_usd": (
            result.get("spend", {}).get("cap_usd")
            if isinstance(result.get("spend"), dict)
            else None
        ),
        "embedding_calls": len(result.get("embedding_usage", [])),
        "generation_calls": len(result.get("generation_usage", [])),
        "embedding_usage": result.get("embedding_usage"),
        "generation_usage": result.get("generation_usage"),
        "investigation": (
            {
                key: result["investigation"].get(key)
                for key in (
                    "refused",
                    "refusal_reason",
                    "category",
                    "result",
                    "confidence",
                    "evidence_count",
                    "clause_ids",
                )
            }
            if result.get("investigation")
            else None
        ),
        "policy_ref_count": len(
            (result.get("investigation") or {}).get("policy_refs", [])
        ),
        "claim_count": len((result.get("investigation") or {}).get("claims", [])),
        "refusals": [
            {
                "label": row["label"],
                "refused": row["refused"],
                "reason": row["refusal_reason"],
                "model_calls": row["model_calls"],
            }
            for row in result.get("refusal_checks", [])
        ],
        "steps": [
            {
                key: row.get(key)
                for key in (
                    "name",
                    "status",
                    "seconds",
                    "redis_spend_delta_usd",
                    "embedding_calls",
                    "generation_calls",
                    "error_type",
                    "safe_error",
                )
                if key in row
            }
            for row in result.get("steps", [])
        ],
        "error_type": result.get("error_type"),
        "safe_error": result.get("safe_error"),
        "artifact": str(args.output),
    }
    print(json.dumps(summary, indent=2, default=str))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
