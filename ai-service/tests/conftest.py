"""Pytest configuration and shared fixtures."""
import os
import pytest

from app.services.storage.service import get_storage_service, StorageBackend


@pytest.fixture(autouse=True)
def default_storage_in_memory(monkeypatch):
    """Ensure tests default to in-memory storage unless explicitly testing S3."""
    from app.core.config import get_settings
    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    monkeypatch.setenv("STORAGE_BACKEND", "in_memory")
    service = get_storage_service(backend=StorageBackend.IN_MEMORY)
    service.clear()
    yield
    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
