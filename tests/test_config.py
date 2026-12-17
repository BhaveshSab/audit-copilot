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


def test_invalid_threshold_or_agent_mode_fails_closed(monkeypatch):
    monkeypatch.setenv("COPILOT_RELEVANCE_THRESHOLD", "1.1")
    with pytest.raises(ValueError, match="RELEVANCE_THRESHOLD"):
        Settings.env()
    monkeypatch.setenv("COPILOT_RELEVANCE_THRESHOLD", "0.45")
    monkeypatch.setenv("COPILOT_AGENT_MODE", "autonomous")
    with pytest.raises(ValueError, match="AGENT_MODE"):
        Settings.env()
