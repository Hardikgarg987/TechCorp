"""
langfuse_config.py — Initialises Langfuse client from env vars + config.
Compatible with Langfuse Python SDK v3/v4 (OTEL-based, released June 2025).
The new SDK uses get_client() + context managers — no more .trace()/.span() on the client object.
Falls back to a no-op stub when Langfuse is disabled or keys are missing.
"""
from __future__ import annotations
import logging
import os
from contextlib import contextmanager
from typing import Any

from config_loader import get

logger = logging.getLogger(__name__)

_initialised = False
_enabled: bool = get("langfuse.enabled", False)


def init_langfuse() -> bool:
    """
    Initialise the Langfuse SDK singleton via env vars.
    The new SDK reads LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL
    automatically from the environment — no constructor arguments needed.
    Returns True if successfully initialised, False otherwise.
    """
    global _initialised
    if _initialised:
        return True

    if not _enabled:
        logger.info("[Langfuse] Disabled via config — tracing is no-op")
        return False

    public_key = os.environ.get("LANGFUSE_PUBLIC_KEY")
    secret_key = os.environ.get("LANGFUSE_SECRET_KEY")
    host = get("langfuse.host", "https://cloud.langfuse.com")

    if not public_key or not secret_key:
        logger.warning(
            "[Langfuse] LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY not set — tracing is no-op. "
            "Set them as environment variables to enable tracing."
        )
        return False

    # The new SDK reads from env vars automatically; we set them here
    # so callers only need to set LANGFUSE_* vars OR use config.yaml host override.
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", secret_key)
    os.environ.setdefault("LANGFUSE_BASE_URL", host)

    try:
        from langfuse import get_client as _lf_get_client
        client = _lf_get_client()
        logger.info(f"[Langfuse] Connected to {host}")
        _initialised = True
        return True
    except ImportError:
        logger.warning("[Langfuse] langfuse package not installed — tracing is no-op")
        return False
    except Exception as e:
        logger.warning(f"[Langfuse] Init failed: {e} — tracing is no-op")
        return False


def get_client():
    """
    Returns the live Langfuse client (new SDK singleton) or a no-op stub.
    Always safe to call — never raises.
    """
    if init_langfuse():
        try:
            from langfuse import get_client as _lf_get_client
            return _lf_get_client()
        except Exception:
            pass
    return _NoOpClient()


# ── No-op stub ────────────────────────────────────────────────────────────────
# Used when Langfuse is disabled or unavailable.
# Mirrors the new SDK's context-manager API so tracing_utils works identically.

class _NoOpObservation:
    """Stub for a span or generation context."""
    def update(self, **kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class _NoOpClient:
    """Silent no-op stub matching the new Langfuse SDK surface."""

    @contextmanager
    def start_as_current_observation(self, **kwargs):
        yield _NoOpObservation()

    def start_observation(self, **kwargs) -> _NoOpObservation:
        return _NoOpObservation()

    def update_current_observation(self, **kwargs) -> None:
        pass

    def update_current_trace(self, **kwargs) -> None:
        pass

    def flush(self) -> None:
        pass

    def shutdown(self) -> None:
        pass
