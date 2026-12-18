"""Explicit embedding ingestion into the dedicated copilot DB."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from .config import Settings
from .limits import RedisLimits
from .models import Clause
from .retrieval import CORPUS, PgRetrieval, make_embedder


async def run_ingest(settings, clauses):
    from redis.asyncio import Redis

    client = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        limiter = RedisLimits(
            client, daily_spend_cap_usd=settings.daily_spend_cap_usd
        )
        embedder = make_embedder(settings, spend_limiter=limiter)
        retrieval = PgRetrieval(settings.database_url, embedder)
        await retrieval.ingest(clauses)
        return embedder.usage
    finally:
        await client.aclose()


def load_env_file(path):
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--corpus", type=Path, default=CORPUS)
    p.add_argument("--allow-paid-embeddings", action="store_true")
    p.add_argument(
        "--env-file",
        type=Path,
        default=Path(".env") if Path(".env").exists() else None,
        help="Private env file to load (default: .env if present); values are not printed",
    )
    args = p.parse_args()
    if not args.allow_paid_embeddings:
        p.error(
            "Ingestion calls the embedding API; explicit --allow-paid-embeddings is required"
        )
    if args.env_file:
        if not args.env_file.exists():
            p.error("env file not found")
        load_env_file(args.env_file)
    s = Settings.env()
    if not s.database_url:
        p.error("COPILOT_DATABASE_URL required")
    if not s.redis_url:
        p.error("COPILOT_REDIS_URL required for spend-capped embedding ingest")
    clauses = [Clause(**x) for x in json.loads(args.corpus.read_text())]
    if len({c.id for c in clauses}) != len(clauses):
        p.error("Duplicate clause IDs")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    usage = asyncio.run(run_ingest(s, clauses))
    capped = sum(
        (entry.get("cap_charged_usd") or 0) for entry in usage
    )
    print(
        f"Ingested {len(clauses)} clauses. Authored demo policies are not real organizational rules. "
        f"Embedding API calls: {len(usage)}; conservative cap-charged estimate: ${capped:.6f}."
    )


if __name__ == "__main__":
    main()
