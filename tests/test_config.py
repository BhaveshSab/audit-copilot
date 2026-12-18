import pytest

from audit_copilot.config import Settings


def test_relevance_threshold_and_agent_mode_are_configurable(monkeypatch):
    monkeypatch.setenv("COPILOT_RELEVANCE_THRESHOLD", "0.62")
    monkeypatch.setenv("COPILOT_AGENT_MODE", "multi")
    settings = Settings.env()
    assert settings.relevance_threshold == 0.62
    assert settings.agent_mode == "multi"


def test_live_mode_requires_shared_redis_and_finite_spend_cap(monkeypatch):
    monkeypatch.setenv("COPILOT_MODE", "live")
    monkeypatch.setenv("ASSETFLOW_URL", "https://assetflow.example/api")
    monkeypatch.delenv("COPILOT_REDIS_URL", raising=False)
    with pytest.raises(ValueError, match="COPILOT_REDIS_URL"):
        Settings.env()
    monkeypatch.setenv("COPILOT_REDIS_URL", "redis://redis:6379/0")
    monkeypatch.setenv("COPILOT_DAILY_SPEND_CAP_USD", "inf")
    with pytest.raises(ValueError, match="DAILY_SPEND_CAP"):
        Settings.env()


def test_spend_cap_defaults_to_disabled_and_rejects_negative(monkeypatch):
    monkeypatch.delenv("COPILOT_DAILY_SPEND_CAP_USD", raising=False)
    assert Settings.env().daily_spend_cap_usd == 0.0
    monkeypatch.setenv("COPILOT_DAILY_SPEND_CAP_USD", "-1")
    with pytest.raises(ValueError, match="DAILY_SPEND_CAP"):
        Settings.env()


def test_mcp_read_config_omits_runtime_controls_but_still_validates_url(monkeypatch):
    monkeypatch.setenv("COPILOT_MODE", "live")
    monkeypatch.setenv("ASSETFLOW_URL", "https://assetflow.example/api")
    monkeypatch.delenv("COPILOT_REDIS_URL", raising=False)
    settings = Settings.env(require_runtime_controls=False)
    assert settings.mode == "live"
    assert settings.redis_url == ""
    monkeypatch.setenv("ASSETFLOW_URL", "http://remote.example/api")
    with pytest.raises(ValueError, match="HTTPS"):
        Settings.env(require_runtime_controls=False)


def test_embedding_provider_defaults_follow_llm_provider(monkeypatch):
    for name in (
        "COPILOT_EMBEDDING_PROVIDER",
        "COPILOT_EMBEDDING_MODEL",
        "COPILOT_EMBEDDING_DIM",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    settings = Settings.env()
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.embedding_provider == "gemini"
    assert settings.embedding_model == "gemini-embedding-001"
    assert settings.embedding_dim == 1536
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    settings = Settings.env()
    assert settings.embedding_provider == "openai"
    assert settings.embedding_model == "text-embedding-3-small"


def test_embedding_config_override_and_validation(monkeypatch):
    monkeypatch.setenv("COPILOT_EMBEDDING_PROVIDER", "openai")
    monkeypatch.setenv("COPILOT_EMBEDDING_MODEL", "custom-embedding")
    monkeypatch.setenv("COPILOT_EMBEDDING_DIM", "1536")
    settings = Settings.env()
    assert settings.embedding_provider == "openai"
    assert settings.embedding_model == "custom-embedding"
    assert settings.embedding_dim == 1536
    monkeypatch.setenv("COPILOT_EMBEDDING_PROVIDER", "other")
    with pytest.raises(ValueError, match="embedding provider"):
        Settings.env()
    monkeypatch.setenv("COPILOT_EMBEDDING_PROVIDER", "gemini")
    for dim in ("768", "0"):
        monkeypatch.setenv("COPILOT_EMBEDDING_DIM", dim)
        with pytest.raises(ValueError, match="EMBEDDING_DIM"):
            Settings.env()


def test_invalid_threshold_or_agent_mode_fails_closed(monkeypatch):
    monkeypatch.setenv("COPILOT_RELEVANCE_THRESHOLD", "1.1")
    with pytest.raises(ValueError, match="RELEVANCE_THRESHOLD"):
        Settings.env()
    monkeypatch.setenv("COPILOT_RELEVANCE_THRESHOLD", "0.45")
    monkeypatch.setenv("COPILOT_AGENT_MODE", "autonomous")
    with pytest.raises(ValueError, match="AGENT_MODE"):
        Settings.env()
