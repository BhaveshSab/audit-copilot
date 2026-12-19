import json

import httpx
import pytest
from audit_copilot.config import Settings
from audit_copilot.models import EvidenceReport, Finding
from audit_copilot.providers import LLM, Budget, strict_json_schema
from audit_copilot.retrieval import (
    EmbeddingProviderError,
    GeminiEmbedder,
    make_embedder,
)


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-not-real")
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-real")


@pytest.mark.parametrize("provider", ["openai", "gemini"])
async def test_provider_contract(provider):
    def handle(req):
        body = json.loads(req.content)
        text = json.dumps({"facts": [], "summary": "No evidence"})
        assert "test-not-real" not in req.url.query.decode()
        if provider == "openai":
            fmt = body["response_format"]
            assert fmt["type"] == "json_schema"
            assert fmt["json_schema"]["strict"] is True
            assert fmt["json_schema"]["schema"]["additionalProperties"] is False
            assert set(fmt["json_schema"]["schema"]["required"]) == {
                "facts",
                "summary",
            }
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": text}}],
                    "usage": {"total_tokens": 42},
                },
            )
        assert req.headers["x-goog-api-key"] == "test-not-real"
        config = body["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert config["responseJsonSchema"]["additionalProperties"] is False
        assert set(config["responseJsonSchema"]["required"]) == {
            "facts",
            "summary",
        }
        assert config["maxOutputTokens"] == 8192
        assert config["thinkingConfig"] == {"thinkingLevel": "minimal"}
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": text}]}}],
                "usageMetadata": {"totalTokenCount": 42},
            },
        )

    llm = LLM(Settings(provider=provider), transport=httpx.MockTransport(handle))
    assert (await llm.generate("Evidence", [], EvidenceReport)).summary == "No evidence"
    assert llm.budget.calls == 1
    assert llm.budget.usage[0]["cost_usd"] is None


@pytest.mark.parametrize("provider", ["openai", "gemini"])
async def test_verify_provider_metadata(provider):
    def handle(req):
        assert req.method == "GET"
        assert "test-not-real" not in req.url.query.decode()
        if provider == "openai":
            assert req.headers["authorization"] == "Bearer test-not-real"
            assert req.url.host == "api.openai.com"
        else:
            assert req.headers["x-goog-api-key"] == "test-not-real"
            assert req.url.host == "generativelanguage.googleapis.com"
        return httpx.Response(200, json={})

    result = await LLM(
        Settings(provider=provider), transport=httpx.MockTransport(handle)
    ).verify()
    assert result["verified"] is True
    assert result["provider"] == provider


async def test_verify_failure_is_reported_without_raising():
    llm = LLM(
        Settings(provider="gemini"),
        transport=httpx.MockTransport(lambda req: httpx.Response(403, json={})),
    )
    result = await llm.verify()
    assert result["verified"] is False
    assert result["provider"] is None
    assert result["errors"]["gemini"] == 403


def test_strict_json_schema_keeps_structure_and_omits_limits():
    schema = strict_json_schema(Finding.model_json_schema())
    encoded = json.dumps(schema)
    for key in (
        "maxItems",
        "minLength",
        "maxLength",
        "minimum",
        "maximum",
        "title",
    ):
        assert f'"{key}"' not in encoded
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    claim = schema["$defs"]["Claim"]
    assert claim["additionalProperties"] is False
    assert set(claim["required"]) == set(claim["properties"])


async def test_transient_failover():
    counts = {"openai": 0, "gemini": 0}

    def handle(req):
        if req.url.host == "api.openai.com":
            counts["openai"] += 1
            return httpx.Response(503, json={})
        counts["gemini"] += 1
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": '{"facts":[],"summary":"Fallback"}'}]
                        }
                    }
                ]
            },
        )

    llm = LLM(Settings(fallback="gemini"), transport=httpx.MockTransport(handle))
    assert (await llm.generate("Evidence", [], EvidenceReport)).summary == "Fallback"
    assert counts == {"openai": 3, "gemini": 1}


async def test_rate_limit_stops_immediately_without_retry_or_failover():
    counts = {"openai": 0, "gemini": 0}

    def handle(req):
        if req.url.host == "api.openai.com":
            counts["openai"] += 1
            return httpx.Response(429, json={})
        counts["gemini"] += 1
        return httpx.Response(200, json={})

    llm = LLM(Settings(fallback="gemini"), transport=httpx.MockTransport(handle))
    with pytest.raises(httpx.HTTPStatusError) as exc:
        await llm.generate("Evidence", [], EvidenceReport)
    assert exc.value.response.status_code == 429
    assert counts == {"openai": 1, "gemini": 0}


async def test_auth_and_schema_failures_not_retried():
    for status in (400, 401, 403):
        llm = LLM(
            Settings(fallback="gemini"),
            transport=httpx.MockTransport(
                lambda r, status=status: httpx.Response(status, json={})
            ),
        )
        with pytest.raises(httpx.HTTPStatusError):
            await llm.generate("Evidence", [], EvidenceReport)
        assert llm.budget.calls == 1
    llm = LLM(
        Settings(),
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200, json={"choices": [{"message": {"content": '{"unexpected":true}'}}]}
            )
        ),
    )
    with pytest.raises(ValueError):
        await llm.generate("Evidence", [], EvidenceReport)
    assert llm.budget.calls == 1


def test_budget():
    b = Budget(max_calls=1, max_input_chars=10)
    b.spend(5)
    with pytest.raises(ValueError):
        b.spend(1)
    with pytest.raises(ValueError):
        Budget(max_input_chars=1).spend(2)


async def test_gemini_embedder_batch_contract():
    seen = []

    def handle(req):
        assert req.url.path.endswith("/models/gemini-embedding-001:batchEmbedContents")
        assert "key=" not in str(req.url)
        assert req.headers["x-goog-api-key"] == "test-gemini-key"
        body = json.loads(req.content)
        assert [r["model"] for r in body["requests"]] == [
            "models/gemini-embedding-001",
            "models/gemini-embedding-001",
        ]
        assert [r["content"]["parts"][0]["text"] for r in body["requests"]] == [
            "alpha",
            "beta",
        ]
        assert body["requests"][0]["outputDimensionality"] == 4
        assert body["requests"][0]["taskType"] == "RETRIEVAL_DOCUMENT"
        assert "embedContentConfig" not in body["requests"][0]
        seen.append(body)
        return httpx.Response(
            200,
            json={
                "embeddings": [
                    {"values": [3, 0, 4, 0]},
                    {"values": [0, 5, 0, 0]},
                ]
            },
        )

    embedder = GeminiEmbedder(
        "test-gemini-key",
        "gemini-embedding-001",
        4,
        transport=httpx.MockTransport(handle),
    )
    vectors = await embedder.embed(["alpha", "beta"], task_type="document")
    assert vectors[0] == pytest.approx([0.6, 0, 0.8, 0])
    assert vectors[1] == pytest.approx([0, 1, 0, 0])
    assert len(seen) == 1


async def test_gemini_embedder_query_task_and_embedding_2():
    def handle(req):
        body = json.loads(req.content)
        config = body["requests"][0]
        if "gemini-embedding-2" in req.url.path:
            assert "taskType" not in config
        else:
            assert config["taskType"] == "RETRIEVAL_QUERY"
        assert config["outputDimensionality"] == 4
        return httpx.Response(200, json={"embeddings": [{"values": [2, 2, 0, 0]}]})

    transport = httpx.MockTransport(handle)
    v1 = GeminiEmbedder("k", "gemini-embedding-001", 4, transport=transport)
    query_vectors = await v1.embed(["query"], task_type="query")
    assert query_vectors[0] == pytest.approx([0.70710678, 0.70710678, 0, 0])
    v2 = GeminiEmbedder("k", "models/gemini-embedding-2", 4, transport=transport)
    assert len(await v2.embed(["query"], task_type="query")) == 1


async def test_gemini_embedder_rejects_invalid_responses():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiEmbedder("")
    for payload in (
        {"embeddings": []},
        {"embeddings": [{"values": [1, 2]}]},
        {"embeddings": [{"values": [0, 0, 0, 0]}]},
        {"embeddings": [{"values": ["1", 0, 0, 0]}]},
        {"embeddings": [None]},
        {"items": []},
    ):
        embedder = GeminiEmbedder(
            "k",
            "gemini-embedding-001",
            4,
            transport=httpx.MockTransport(
                lambda r, payload=payload: httpx.Response(200, json=payload)
            ),
            retry_delay=0,
        )
        with pytest.raises(ValueError, match="Embedding|embedding"):
            await embedder.embed(["alpha"])
    broken = GeminiEmbedder(
        "k",
        "gemini-embedding-001",
        4,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, content=b"not-json")
        ),
        retry_delay=0,
    )
    with pytest.raises(ValueError, match="Invalid embedding response"):
        await broken.embed(["alpha"])


async def test_gemini_embedder_retries_server_error_once():
    calls = []

    def handle(req):
        calls.append(req.url.path)
        if len(calls) == 1:
            return httpx.Response(503, json={"error": "temporary failure"})
        return httpx.Response(200, json={"embeddings": [{"values": [3, 4, 0, 0]}]})

    embedder = GeminiEmbedder(
        "k",
        "gemini-4-embedding",
        4,
        transport=httpx.MockTransport(handle),
        retry_delay=0,
    )
    vectors = await embedder.embed(["alpha"])
    assert vectors[0] == pytest.approx([0.6, 0.8, 0, 0])
    assert len(calls) == 2


async def test_gemini_embedder_errors_are_safe_and_not_retried():
    calls = []

    def rate_limited(req):
        calls.append(req.url.path)
        return httpx.Response(
            429, json={"error": "secret-provider-body test-key-value"}
        )

    for status in (400, 401, 403):
        calls.clear()
        embedder = GeminiEmbedder(
            "test-key-value",
            "gemini-embedding-001",
            4,
            transport=httpx.MockTransport(
                lambda r, status=status: (
                    calls.append(r.url.path)
                    or httpx.Response(
                        status, json={"error": "secret-provider-body test-key-value"}
                    )
                )
            ),
            retry_delay=0,
        )
        with pytest.raises(EmbeddingProviderError) as exc:
            await embedder.embed(["alpha"])
        assert f"HTTP {status}" in str(exc.value)
        assert len(calls) == 1
        assert "test-key-value" not in str(exc.value)
        assert "secret-provider-body" not in str(exc.value)

    calls.clear()
    limited = GeminiEmbedder(
        "test-key-value",
        "gemini-embedding-001",
        4,
        transport=httpx.MockTransport(rate_limited),
        retry_delay=0,
    )
    with pytest.raises(EmbeddingProviderError, match="HTTP 429") as exc:
        await limited.embed(["alpha"])
    assert len(calls) == 1
    assert "test-key-value" not in str(exc.value)


def timeout_handler(req):
    raise httpx.ReadTimeout("secret-timeout-detail test-key-value")


async def test_gemini_embedder_timeout_is_safe():
    calls = []

    def handler(req):
        calls.append(req.url.path)
        timeout_handler(req)

    embedder = GeminiEmbedder(
        "test-key-value",
        "gemini-embedding-001",
        4,
        transport=httpx.MockTransport(handler),
        retry_delay=0,
    )
    with pytest.raises(EmbeddingProviderError, match="timed out|connect") as exc:
        await embedder.embed(["alpha"])
    assert len(calls) == 2
    assert "secret-timeout-detail" not in str(exc.value)
    assert "test-key-value" not in str(exc.value)


def test_make_embedder_follows_configured_provider(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    gemini = make_embedder(
        Settings(
            provider="gemini",
            embedding_provider="gemini",
            embedding_model="gemini-embedding-001",
        )
    )
    assert isinstance(gemini, GeminiEmbedder)
    assert gemini.model == "gemini-embedding-001"
    assert isinstance(make_embedder(Settings(provider="gemini")), GeminiEmbedder)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        make_embedder(Settings(provider="openai"))
    with pytest.raises(ValueError, match="Unsupported embedding provider"):
        make_embedder(Settings(provider="openai", embedding_provider="other"))


def test_cost_requires_explicit_rates(monkeypatch):
    from audit_copilot.providers import cost_for

    monkeypatch.delenv("COPILOT_PRICES_JSON", raising=False)
    assert cost_for("openai", {"prompt_tokens": 100, "completion_tokens": 50}) is None
    monkeypatch.setenv(
        "COPILOT_PRICES_JSON",
        '{"openai":{"input_per_million":1,"output_per_million":2}}',
    )
    assert cost_for("openai", {"prompt_tokens": 100, "completion_tokens": 50}) == 0.0002
