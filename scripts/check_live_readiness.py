"""Read-only live-mode readiness check.

Loads an env file (or the current environment), validates config, and checks:
1. pgvector database reachability and policy corpus rows;
2. Redis ping;
3. generation and embedding provider key presence with free auth checks
   (model list).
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
from audit_copilot.retrieval import make_embedder  # noqa: E402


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
    embedding_provider = settings.embedding_provider or settings.provider
    chat_providers = {p for p in [settings.provider, settings.fallback] if p}
    for provider in sorted(chat_providers | {embedding_provider}):
        rates = data.get(provider)
        if not isinstance(rates, dict):
            return False, f"no rates for provider {provider}"
        required = []
        if provider in chat_providers:
            required += ["input_per_million", "output_per_million"]
        if provider == embedding_provider:
            required += ["embedding_input_per_million"]
        for field in required:
            try:
                value = float(rates[field])
            except (KeyError, TypeError, ValueError):
                return False, f"rates for {provider} need {field}"
            if not math.isfinite(value) or value < 0:
                return False, f"rates for {provider} {field} must be finite and non-negative"
    return True, "prices parsed for chat and embedding providers"


def check_database(dsn, expected_dim=1536):
    import psycopg

    with psycopg.connect(dsn, connect_timeout=20) as db:
        db.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        table = db.execute(
            "SELECT to_regclass('public.copilot_clause')::text"
        ).fetchone()[0]
        if table is None:
            return False, "table copilot_clause is missing; apply schema.sql"
        vector = db.execute(
            "SELECT extversion FROM pg_extension WHERE extname='vector'"
        ).fetchone()
        columns = dict(
            db.execute(
                "SELECT attname, format_type(atttypid, atttypmod) "
                "FROM pg_attribute WHERE attrelid='public.copilot_clause'::regclass "
                "AND attnum>0 AND NOT attisdropped "
                "AND attname IN ('embedding','search')"
            ).fetchall()
        )
        rows = db.execute("SELECT count(*) FROM copilot_clause").fetchone()[0]
        active = db.execute(
            "SELECT count(*) FROM copilot_clause WHERE active"
        ).fetchone()[0]
    if vector is None:
        return False, "pgvector extension is missing"
    embedding_type = columns.get("embedding")
    expected_type = f"vector({expected_dim})"
    if embedding_type != expected_type:
        return False, f"embedding column is {embedding_type}, expected {expected_type}"
    if columns.get("search") != "tsvector":
        return False, f"search column is {columns.get('search')}, expected tsvector"
    if rows == 0:
        return False, (
            f"pgvector {vector[0]} ok, embedding {embedding_type}; copilot_clause is empty; "
            "run python -m audit_copilot.ingest --allow-paid-embeddings"
        )
    return True, (
        f"pgvector {vector[0]} ok, embedding {embedding_type}, "
        f"{rows} clauses ({active} active)"
    )


async def check_redis(url):
    from redis.asyncio import Redis

    client = Redis.from_url(url, decode_responses=True, socket_timeout=15)
    try:
        if not await client.ping():
            return False, "ping returned false"
        return True, "ping ok"
    finally:
        await client.aclose()


async def load_provider_models(provider, key):
    if provider == "gemini":
        url = "https://generativelanguage.googleapis.com/v1beta/models"
        headers = {"x-goog-api-key": key}
        models = {}
        params = {"pageSize": 1000}
        async with httpx.AsyncClient(timeout=20) as client:
            for _ in range(10):
                response = await client.get(url, headers=headers, params=params)
                if response.status_code != 200:
                    return None, response.status_code
                data = response.json()
                for item in data.get("models", []):
                    name = str(item.get("name", "")).removeprefix("models/")
                    if name:
                        models[name] = set(
                            item.get("supportedGenerationMethods") or []
                        )
                token = data.get("nextPageToken")
                if not token:
                    break
                params = {"pageSize": 1000, "pageToken": token}
        return models, 200
    if provider == "openai":
        url = "https://api.openai.com/v1/models"
        headers = {"Authorization": f"Bearer {key}"}
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(url, headers=headers)
        if response.status_code != 200:
            return None, response.status_code
        data = response.json()
        return {
            str(item.get("id", "")): set()
            for item in data.get("data", [])
            if item.get("id")
        }, 200
    return None, None


async def check_provider_key(provider, model=None, required_methods=None):
    if provider == "openai":
        key = os.getenv("OPENAI_API_KEY", "")
    elif provider == "gemini":
        key = os.getenv("GEMINI_API_KEY", "")
    else:
        return False, f"unsupported provider {provider}"
    if not key:
        return False, f"missing API key for {provider}"
    models, status = await load_provider_models(provider, key)
    if status is None:
        return False, f"unsupported provider {provider}"
    if status != 200:
        return False, f"{provider} auth returned HTTP {status}"
    detail = f"{provider} key authenticates (credits and quota not checked)"
    if model:
        normalized = model.removeprefix("models/")
        methods = models.get(normalized)
        if methods is None:
            return (
                False,
                f"{provider} key authenticates, but configured model {normalized} is not listed",
            )
        if required_methods:
            available = methods & set(required_methods)
            if not available:
                return (
                    False,
                    f"{provider} model {normalized} is listed without an expected method; "
                    f"found {', '.join(sorted(methods)) or 'none'}",
                )
            detail = (
                f"{provider} key authenticates; model {normalized} listed "
                f"({', '.join(sorted(available))}); credits and quota not checked"
            )
        else:
            detail = (
                f"{provider} key authenticates; model {normalized} listed; "
                "credits and quota not checked"
            )
    return True, detail


async def check_provider(settings):
    model = (
        settings.gemini_model
        if settings.provider == "gemini"
        else settings.openai_model
    )
    required = ["generateContent"] if settings.provider == "gemini" else None
    return await check_provider_key(
        settings.provider, model=model, required_methods=required
    )


async def check_embedding_provider(settings, model=None):
    provider = settings.embedding_provider or settings.provider
    required = (
        ["embedContent", "batchEmbedContents", "asyncBatchEmbedContent"]
        if provider == "gemini"
        else None
    )
    return await check_provider_key(
        provider, model=model, required_methods=required
    )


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
            ok, detail = check_database(settings.database_url, settings.embedding_dim)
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

    embedder = None
    try:
        embedder = make_embedder(settings)
        record(
            "embeddings",
            True,
            f"provider={embedder.provider} model={embedder.model} dim={embedder.dim}",
        )
    except Exception as exc:
        record("embeddings", False, f"{type(exc).__name__}: {str(exc)[:160]}")
    try:
        ok, detail = await check_embedding_provider(
            settings, model=embedder.model if embedder else None
        )
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {str(exc)[:160]}"
    record("embedding_provider", ok, detail)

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
