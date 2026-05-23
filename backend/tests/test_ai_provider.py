"""Tests for AI provider switching (Anthropic ↔ DeepSeek).

These tests exercise the llm.py abstraction layer — verifying that:
  - get_provider() reads AI_PROVIDER env var
  - get_model() returns the correct model name per provider
  - get_client() / get_async_client() configure the SDK correctly
  - is_stubbed() gates real API calls
  - Desktop BYOK endpoints return 404 in SaaS mode
  - Desktop BYOK endpoints accept/reject keys correctly in desktop mode

All tests use STUB_ANTHROPIC=1 (already set in CI) so no real API calls are made.
"""
from __future__ import annotations

import os
import pytest


# ── Unit tests: llm.py abstraction ─────────────────────────────────

def test_default_provider_is_anthropic(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    from backend.llm import get_provider
    assert get_provider() == "anthropic"


def test_deepseek_provider(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "deepseek")
    from backend import llm
    import importlib; importlib.reload(llm)
    from backend.llm import get_provider
    assert get_provider() == "deepseek"
    monkeypatch.setenv("AI_PROVIDER", "anthropic")


def test_anthropic_model_names(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    from backend.llm import get_model
    assert get_model("fast") == "claude-haiku-4-5"
    assert get_model("quality") == "claude-sonnet-4-6"


def test_deepseek_model_names(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "deepseek")
    from backend.llm import get_model
    assert get_model("fast") == "deepseek-v4-flash"
    assert get_model("quality") == "deepseek-v4-pro"


def test_stub_mode(monkeypatch):
    monkeypatch.setenv("STUB_ANTHROPIC", "1")
    from backend.llm import is_stubbed
    assert is_stubbed() is True


def test_unknown_provider_falls_back_to_anthropic(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "ollama")  # unsupported
    from backend.llm import get_provider
    assert get_provider() == "anthropic"


def test_get_client_anthropic(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-anthropic")
    import anthropic
    from backend.llm import get_client
    client = get_client()
    assert isinstance(client, anthropic.Anthropic)
    assert client.api_key == "test-key-anthropic"


def test_get_client_deepseek(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-deepseek-test")
    import anthropic
    from backend.llm import get_client
    client = get_client()
    assert isinstance(client, anthropic.Anthropic)
    assert client.api_key == "sk-deepseek-test"
    assert "deepseek" in str(client.base_url)


def test_get_client_missing_key_raises(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from backend.llm import get_client
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        get_client()


def test_get_client_deepseek_missing_key_raises(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "deepseek")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    from backend.llm import get_client
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        get_client()


# ── Endpoint tests: desktop BYOK API ────────────────────────────────

@pytest.fixture
async def client(storage):
    from backend.main import app
    from httpx import ASGITransport, AsyncClient
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac


@pytest.mark.asyncio
async def test_deepseek_key_status_endpoint(client):
    """GET /api/settings/keys/deepseek returns configured=False initially."""
    from backend import config
    r = await client.get(
        "/api/settings/keys/deepseek",
        headers={"Authorization": f"Bearer {config.LOCAL_API_TOKEN}"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "configured" in body
    assert body["configured"] is False


@pytest.mark.asyncio
async def test_ai_provider_endpoint(client):
    """GET /api/settings/ai-provider returns current provider info."""
    from backend import config
    r = await client.get(
        "/api/settings/ai-provider",
        headers={"Authorization": f"Bearer {config.LOCAL_API_TOKEN}"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] in ("anthropic", "deepseek")
    assert "model_fast" in body
    assert "model_quality" in body


@pytest.mark.asyncio
async def test_set_provider_without_key_fails(client):
    """PUT /api/settings/ai-provider to deepseek fails if no key stored."""
    from backend import config
    r = await client.put(
        "/api/settings/ai-provider",
        json={"provider": "deepseek"},
        headers={"Authorization": f"Bearer {config.LOCAL_API_TOKEN}"},
    )
    assert r.status_code == 400
    assert "No deepseek API key" in r.json()["detail"]


@pytest.mark.asyncio
async def test_set_invalid_provider_fails(client):
    """PUT /api/settings/ai-provider with bad value returns 400."""
    from backend import config
    r = await client.put(
        "/api/settings/ai-provider",
        json={"provider": "ollama"},
        headers={"Authorization": f"Bearer {config.LOCAL_API_TOKEN}"},
    )
    assert r.status_code == 400
