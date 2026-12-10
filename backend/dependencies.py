"""FastAPI dependency providers for store and AI extractor."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from backend.config import Settings, get_settings
from backend.services.gemini_service import GeminiExtractor
from backend.services.store import DataStore, InMemoryStore, SupabaseStore


@lru_cache
def _cached_memory_store() -> InMemoryStore:
    return InMemoryStore()


def get_store(settings: Settings = Depends(get_settings)) -> DataStore:
    """Return SupabaseStore in staging/production/configured dev, and InMemoryStore in test or unconfigured local dev."""
    if settings.app_env == "test" or (
        settings.app_env == "development" and not settings.supabase_url.strip()
    ):
        return _cached_memory_store()
    return SupabaseStore(settings)


def get_extractor(settings: Settings = Depends(get_settings)) -> GeminiExtractor:
    """Return backend-only GeminiExtractor."""
    return GeminiExtractor(settings)
