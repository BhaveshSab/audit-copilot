"""Read-only live-mode readiness check.

Loads an env file (or the current environment), validates config, and checks:
1. pgvector database reachability and policy corpus rows;
2. Redis ping;
3. provider key presence and a free auth check (model list).
It never prints secrets, never ingests, and never calls a paid generation or
embedding endpoint. Exit status is 0 only when all required checks pass.
"""

import argparse
import asyncio
import json
import math
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from audit_copilot.config import Settings  # noqa: E402


def load_env_file(path: Path):
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        # Real environment variables win over the file.
        os.environ.setdefault(key, value)


def check_prices(settings):
    raw = os.getenv("COPILOT_PRICES_JSON", "")
    if not raw:
        return False, "COPILOT_PRICES_JSON is not set"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return False, "COPILOT_PRICES_JSON is not valid JSON"
    for provider in [settings.provider, settings.fallback]:
        if not provider:
            continue
        rates = data.get(provider)
        if not isinstance(rates, dict):
            return False, f"no rates for provider {provider}"
        try:
            values = (
                float(rates["input_per_million"]),
                float(rates["output_per_million"]),
            )
        except (KeyError, TypeError, ValueError):
            return False, f"rates for {provider} need input_per_million and output_per_million"
        if not all(math.isfinite(v) and v >= 0 for v in values):
            return False, f"rates for {provider} must be finite and non-negative"
    return True, "prices parsed for configured providers"


def check_database(dsn):
    import psycopg

    with psycopg.connect(dsn, connect_timeout=20) as db:
        table = db.execute(
            "SELECT to_regclass('public.copilot_clause')::text"
        ).fetchone()[0]
        if table is None:
            return False, "table copilot_clause is missing; apply schema.sql"
        vector = db.execute(
            "SELECT count(*) FROM pg_extension WHERE extname='vector'"
        ).fetchone()[0]
        rows = db.execute("SELECT count(*) FROM copilot_clause").fetchone()[0]
        active = db.execute(
            "SELECT count(*) FROM copilot_clause WHERE active"
        ).fetchone()[0]
    if not vector:
        return False, "pgvector extension is missing"
    if rows == 0:
        return False, "copilot_clause is empty; run python -m audit_copilot.ingest --allow-paid-embeddings"
    return True, f"pgvector ok, {rows} clauses ({active} active)"


async def check_redis(url):
    from redis.asyncio import Redis

    client = Redis.from_url(url, decode_responses=True, socket_timeout=15)
    try:
        if not await client.ping():
            return False, "ping returned false"
        return True, "ping ok"
    finally:
        await client.aclose()


async def check_provider(settings):
    if settings.provider == "openai":
        key = os.getenv("OPENAI_API_KEY", "")
        url = "https://api.openai.com/v1/models"
        headers = {"Authorization": f"Bearer {key}"}
    elif settings.provider == "gemini":
        key = os.getenv("GEMINI_API_KEY", "")
        url = "https://generativelanguage.googleapis.com/v1beta/models"
        headers = {"x-goog-api-key": key}
    else:
        return False, f"unsupported provider {settings.provider}"
    if not key:
        return False, f"missing API key for {settings.provider}"
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(url, headers=headers)
    if response.status_code != 200:
        return False, f"{settings.provider} auth returned HTTP {response.status_code}"
    return True, f"{settings.provider} key authenticates (credits and quota not checked)"


async def run(env_file):
    results = []

    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'OK' if ok else 'FAIL'}] {name}: {detail}")

    if env_file:
        if not env_file.exists():
            record("env file", False, f"{env_file.name} not found")
            return 1
        load_env_file(env_file)
        print(f"[OK] env file: loaded {env_file.name} (values not printed)")
    else:
        print("[OK] env file: using current environment")

    try:
        settings = Settings.env()
        record("settings", True, f"mode={settings.mode} provider={settings.provider}")
    except Exception as exc:
        record("settings", False, str(exc))
        return 1

    ok, detail = check_prices(settings)
    record("prices", ok, detail)

    if settings.mode != "live":
        record("mode", False, "COPILOT_MODE must be live for live readiness")
    else:
        record("mode", True, "live mode configured")

    if settings.database_url:
        try:
            ok, detail = check_database(settings.database_url)
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {str(exc)[:160]}"
        record("database", ok, detail)
    else:
        record("database", False, "COPILOT_DATABASE_URL is empty")

    if settings.redis_url:
        try:
            ok, detail = await check_redis(settings.redis_url)
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {str(exc)[:160]}"
        record("redis", ok, detail)
    else:
        record("redis", False, "COPILOT_REDIS_URL is empty")

    try:
        ok, detail = await check_provider(settings)
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {str(exc)[:160]}"
    record("provider", ok, detail)

    failed = [name for name, ok, _ in results if not ok]
    if failed:
        print(f"NOT READY: {len(failed)} check(s) failed: {', '.join(failed)}")
        return 1
    print("READY: config, database, Redis and provider auth checks passed.")
    print("Note: no paid call was made, so credits, quota and live output quality remain unverified.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--env-file",
        type=Path,
        default=ROOT / ".env" if (ROOT / ".env").exists() else None,
        help="Private env file to load (default: .env if present)",
    )
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    raise SystemExit(asyncio.run(run(args.env_file)))


if __name__ == "__main__":
    main()
