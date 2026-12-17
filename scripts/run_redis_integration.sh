#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
compose=(docker compose -f compose.redis-test.yml -p audit-copilot-redis-test)
cleanup() { "${compose[@]}" down --remove-orphans >/dev/null; }
trap cleanup EXIT
"${compose[@]}" up -d --wait redis-test
COPILOT_TEST_REDIS_URL="redis://127.0.0.1:6398/0" .venv/bin/python -m pytest tests/integration/test_real_redis_limits.py -q
