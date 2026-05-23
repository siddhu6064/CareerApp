"""AI provider abstraction for [AppName] backend.

Supports two providers via the same Anthropic SDK client interface:
  - anthropic  → api.anthropic.com  (Claude Haiku 4.5 / Sonnet 4.6)
  - deepseek   → api.deepseek.com/anthropic  (DeepSeek V4 Flash / V4 Pro)

DeepSeek exposes an Anthropic-compatible endpoint so the SDK works unchanged.
Switch providers by setting AI_PROVIDER env var. No other code changes needed.

Model mapping:
  Role         Anthropic            DeepSeek
  ──────────   ──────────────────   ──────────────────
  fast/cheap   claude-haiku-4-5     deepseek-v4-flash
  quality      claude-sonnet-4-6    deepseek-v4-pro

Desktop BYOK:
  AI_PROVIDER=anthropic → ANTHROPIC_API_KEY from settings table
  AI_PROVIDER=deepseek  → DEEPSEEK_API_KEY from settings table
  Both keys can be stored; the active provider determines which is used.

Cost reference (per 1M tokens, May 2026):
  DeepSeek V4 Flash:  $0.14 in / $0.28 out  (cache hit: $0.0028 in)
  DeepSeek V4 Pro:    $0.435 in / $0.87 out  (75% discount active)
  Claude Haiku 4.5:   $0.80 in / $4.00 out
  Claude Sonnet 4.6:  $3.00 in / $15.00 out
"""
from __future__ import annotations

import logging
import os
from typing import Any

import anthropic

log = logging.getLogger(__name__)

# ── Model names ───────────────────────────────────────────────────────

_MODELS: dict[str, dict[str, str]] = {
    "anthropic": {
        "fast":    "claude-haiku-4-5",
        "quality": "claude-sonnet-4-6",
    },
    "deepseek": {
        "fast":    "deepseek-v4-flash",
        "quality": "deepseek-v4-pro",
    },
}

# Named constants used throughout the codebase — resolved at call time so
# switching AI_PROVIDER at runtime (e.g. tests) takes effect immediately.
HAIKU_MODEL   = None  # use get_model("fast")
SONNET_MODEL  = None  # use get_model("quality")


def get_provider() -> str:
    """Return the active AI provider: 'anthropic' | 'deepseek'."""
    provider = os.getenv("AI_PROVIDER", "anthropic").lower()
    if provider not in _MODELS:
        log.warning("Unknown AI_PROVIDER=%r, falling back to 'anthropic'", provider)
        return "anthropic"
    return provider


def get_model(role: str) -> str:
    """Return the model name for a role ('fast' | 'quality') given the active provider."""
    provider = get_provider()
    return _MODELS[provider][role]


def get_client() -> anthropic.Anthropic:
    """Return a configured Anthropic-SDK client for the active provider.

    DeepSeek's Anthropic-compatible endpoint is at:
        https://api.deepseek.com/anthropic
    The SDK hits this instead of api.anthropic.com when base_url is set.
    """
    provider = get_provider()

    if provider == "deepseek":
        api_key = os.getenv("DEEPSEEK_API_KEY", "")
        base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/anthropic")
        if not api_key:
            raise RuntimeError(
                "DEEPSEEK_API_KEY is not set. "
                "Add it to backend/.env or switch AI_PROVIDER=anthropic."
            )
        log.debug("AI client: DeepSeek @ %s  model_fast=%s  model_quality=%s",
                  base_url, get_model("fast"), get_model("quality"))
        return anthropic.Anthropic(api_key=api_key, base_url=base_url)

    # Default: Anthropic
    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. "
            "Add it to backend/.env or set AI_PROVIDER=deepseek with DEEPSEEK_API_KEY."
        )
    log.debug("AI client: Anthropic  model_fast=%s  model_quality=%s",
              get_model("fast"), get_model("quality"))
    return anthropic.Anthropic(api_key=api_key)


def get_async_client() -> anthropic.AsyncAnthropic:
    """Async version of get_client() — used in FastAPI async endpoints."""
    provider = get_provider()

    if provider == "deepseek":
        api_key = os.getenv("DEEPSEEK_API_KEY", "")
        base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/anthropic")
        if not api_key:
            raise RuntimeError("DEEPSEEK_API_KEY is not set.")
        return anthropic.AsyncAnthropic(api_key=api_key, base_url=base_url)

    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set.")
    return anthropic.AsyncAnthropic(api_key=api_key)


# ── Stub support ──────────────────────────────────────────────────────

def is_stubbed() -> bool:
    """True when STUB_ANTHROPIC=1 — applies to all providers."""
    return os.getenv("STUB_ANTHROPIC", "0") == "1"


# ── Convenience call wrappers ─────────────────────────────────────────

async def call_fast(
    messages: list[dict[str, Any]],
    *,
    system: str | None = None,
    max_tokens: int = 1024,
    **kwargs: Any,
) -> anthropic.types.Message:
    """Async call to the fast/cheap model (Haiku or V4 Flash)."""
    if is_stubbed():
        return _stub_message("fast")
    client = get_async_client()
    params: dict[str, Any] = {
        "model": get_model("fast"),
        "max_tokens": max_tokens,
        "messages": messages,
        **kwargs,
    }
    if system:
        params["system"] = system
    return await client.messages.create(**params)


async def call_quality(
    messages: list[dict[str, Any]],
    *,
    system: str | None = None,
    max_tokens: int = 4096,
    **kwargs: Any,
) -> anthropic.types.Message:
    """Async call to the quality model (Sonnet or V4 Pro)."""
    if is_stubbed():
        return _stub_message("quality")
    client = get_async_client()
    params: dict[str, Any] = {
        "model": get_model("quality"),
        "max_tokens": max_tokens,
        "messages": messages,
        **kwargs,
    }
    if system:
        params["system"] = system
    return await client.messages.create(**params)


def _stub_message(role: str) -> anthropic.types.Message:
    """Return a minimal stub Message object for testing."""
    return anthropic.types.Message(
        id=f"stub_{role}_msg",
        type="message",
        role="assistant",
        model=get_model(role),
        content=[anthropic.types.TextBlock(type="text", text="[STUB]")],
        stop_reason="end_turn",
        stop_sequence=None,
        usage=anthropic.types.Usage(input_tokens=0, output_tokens=0),
    )
