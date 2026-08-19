"""Unit tests for Langfuse v4 configuration, client, tracing, and failures.

All tests use mocked Langfuse responses — no live API calls.
"""
import pytest
from unittest.mock import MagicMock, patch

from app.core.config import LangfuseConfigurationError, Settings
from app.services.observability.langfuse_client import (
    TraceMetadata,
    get_langfuse_client,
    get_callback_handler,
    shutdown_langfuse,
    trace_operation,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def test_langfuse_defaults():
    settings = Settings(_env_file=None)
    assert settings.langfuse_enabled is False
    assert settings.langfuse_base_url == "https://cloud.langfuse.com"
    assert settings.langfuse_tracing_environment == "development"


def test_langfuse_config_disabled():
    settings = Settings(_env_file=None, langfuse_enabled=False)
    config = settings.langfuse_config
    assert config["enabled"] is False


def test_langfuse_config_enabled_with_keys():
    settings = Settings(
        _env_file=None,
        langfuse_enabled=True,
        langfuse_public_key="pk-lf-123",
        langfuse_secret_key="sk-lf-456",
        langfuse_base_url="https://custom.langfuse.com",
        langfuse_tracing_environment="staging",
    )
    config = settings.langfuse_config
    assert config["enabled"] is True
    assert config["public_key"] == "pk-lf-123"
    assert config["secret_key"] == "sk-lf-456"
    assert config["base_url"] == "https://custom.langfuse.com"
    assert config["environment"] == "staging"


def test_langfuse_config_enabled_missing_keys():
    settings = Settings(
        _env_file=None,
        langfuse_enabled=True,
        langfuse_public_key="",
        langfuse_secret_key="",
    )
    with pytest.raises(LangfuseConfigurationError, match="LANGFUSE_PUBLIC_KEY"):
        settings.langfuse_config


def test_langfuse_config_enabled_partial_keys():
    settings = Settings(
        _env_file=None,
        langfuse_enabled=True,
        langfuse_public_key="pk-123",
        langfuse_secret_key="",
    )
    with pytest.raises(LangfuseConfigurationError, match="LANGFUSE_SECRET_KEY"):
        settings.langfuse_config


def test_langfuse_config_keys_stripped():
    settings = Settings(
        _env_file=None,
        langfuse_enabled=True,
        langfuse_public_key="  pk-123  ",
        langfuse_secret_key="  sk-456  ",
    )
    config = settings.langfuse_config
    assert config["public_key"] == "pk-123"
    assert config["secret_key"] == "sk-456"


# ---------------------------------------------------------------------------
# Client singleton (v4)
# ---------------------------------------------------------------------------

def test_get_client_returns_none_when_disabled():
    import app.services.observability.langfuse_client as mod

    mod._client = None
    try:
        settings = Settings(_env_file=None, langfuse_enabled=False)
        with patch("app.services.observability.langfuse_client.get_settings", return_value=settings):
            result = get_langfuse_client()
            assert result is None
    finally:
        mod._client = None


def test_get_client_returns_none_when_keys_missing():
    import app.services.observability.langfuse_client as mod

    mod._client = None
    try:
        settings = Settings(_env_file=None, langfuse_enabled=True, langfuse_public_key="")
        with patch("app.services.observability.langfuse_client.get_settings", return_value=settings):
            result = get_langfuse_client()
            assert result is None
    finally:
        mod._client = None


def test_get_client_creates_singleton():
    import app.services.observability.langfuse_client as mod

    mod._client = None
    try:
        settings = Settings(
            _env_file=None,
            langfuse_enabled=True,
            langfuse_public_key="pk-123",
            langfuse_secret_key="sk-456",
        )
        with patch("app.services.observability.langfuse_client.get_settings", return_value=settings):
            with patch("app.services.observability.langfuse_client.Langfuse") as mock_lf:
                mock_lf.return_value = MagicMock()
                client = get_langfuse_client()
                assert client is not None
                # Second call returns same instance
                assert get_langfuse_client() is client
                # v4 constructor uses base_url, not host
                call_kwargs = mock_lf.call_args.kwargs
                assert "base_url" in call_kwargs
                assert "environment" in call_kwargs
    finally:
        mod._client = None


def test_get_client_returns_none_on_init_failure():
    import app.services.observability.langfuse_client as mod

    mod._client = None
    try:
        settings = Settings(
            _env_file=None,
            langfuse_enabled=True,
            langfuse_public_key="pk-123",
            langfuse_secret_key="sk-456",
        )
        with patch("app.services.observability.langfuse_client.get_settings", return_value=settings):
            with patch("app.services.observability.langfuse_client.Langfuse", side_effect=Exception("connection refused")):
                result = get_langfuse_client()
                assert result is None
    finally:
        mod._client = None


def test_shutdown_is_idempotent():
    import app.services.observability.langfuse_client as mod

    mock_client = MagicMock()
    mod._client = mock_client
    shutdown_langfuse()
    assert mod._client is None
    mock_client.flush.assert_called_once()
    mock_client.shutdown.assert_called_once()
    # Second call is safe
    shutdown_langfuse()
    assert mod._client is None


def test_shutdown_handles_flush_failure():
    import app.services.observability.langfuse_client as mod

    mock_client = MagicMock()
    mock_client.flush.side_effect = Exception("flush failed")
    mod._client = mock_client
    # Should not raise
    shutdown_langfuse()
    assert mod._client is None


# ---------------------------------------------------------------------------
# TraceMetadata
# ---------------------------------------------------------------------------

def test_trace_metadata_to_metadata():
    meta = TraceMetadata(
        job_id="job-1",
        project_id="proj-1",
        product_id="prod-1",
        thread_id="thread-1",
        stage="extract",
        environment="staging",
        tags=["test"],
    )
    result = meta.to_metadata()
    assert result["job_id"] == "job-1"
    assert result["project_id"] == "proj-1"
    assert result["product_id"] == "prod-1"
    assert result["thread_id"] == "thread-1"
    assert result["stage"] == "extract"
    assert result["environment"] == "staging"


def test_trace_metadata_empty():
    meta = TraceMetadata()
    result = meta.to_metadata()
    assert result == {}


# ---------------------------------------------------------------------------
# trace_operation (v4)
# ---------------------------------------------------------------------------

def test_trace_operation_returns_none_when_disabled():
    import app.services.observability.langfuse_client as mod

    mod._client = None
    try:
        settings = Settings(_env_file=None, langfuse_enabled=False)
        with patch("app.services.observability.langfuse_client.get_settings", return_value=settings):
            result = trace_operation("test-op")
            assert result is None
    finally:
        mod._client = None


def test_trace_operation_creates_trace_v4():
    import app.services.observability.langfuse_client as mod

    mock_client = MagicMock()
    mock_client.create_trace_id.return_value = "trace-abc-123"
    mock_span = MagicMock()
    mock_client.start_observation.return_value = mock_span
    mock_client.get_trace_url.return_value = "https://cloud.langfuse.com/trace/trace-abc-123"
    mod._client = mock_client
    try:
        meta = TraceMetadata(job_id="j1", thread_id="t1", stage="init")
        result = trace_operation(
            "test-graph",
            metadata=meta,
            input_data={"prompt": "hello"},
            tags=["test"],
        )
        assert result == "trace-abc-123"
        mock_client.create_trace_id.assert_called_once()
        mock_client.start_observation.assert_called_once()
        call_kwargs = mock_client.start_observation.call_args.kwargs
        assert call_kwargs["name"] == "test-graph"
        assert call_kwargs["as_type"] == "chain"
    finally:
        mod._client = None


def test_trace_operation_returns_none_on_failure():
    import app.services.observability.langfuse_client as mod

    mock_client = MagicMock()
    mock_client.create_trace_id.side_effect = Exception("API error")
    mod._client = mock_client
    try:
        result = trace_operation("failing-op")
        assert result is None
    finally:
        mod._client = None


# ---------------------------------------------------------------------------
# Callback handler (v4: langfuse.langchain)
# ---------------------------------------------------------------------------

def test_callback_handler_returns_none_when_disabled():
    import app.services.observability.langfuse_client as mod

    mod._client = None
    try:
        settings = Settings(_env_file=None, langfuse_enabled=False)
        with patch("app.services.observability.langfuse_client.get_settings", return_value=settings):
            result = get_callback_handler()
            assert result is None
    finally:
        mod._client = None


def test_callback_handler_returns_none_when_langchain_missing():
    import app.services.observability.langfuse_client as mod

    mock_client = MagicMock()
    mock_client._public_key = "pk"
    mock_client._secret_key = "sk"
    mock_client._base_url = "https://host.com"
    mod._client = mock_client
    try:
        with patch.dict("sys.modules", {"langchain": None, "langchain.callbacks": None, "langchain.callbacks.base": None}):
            result = get_callback_handler()
            assert result is None
    finally:
        mod._client = None
