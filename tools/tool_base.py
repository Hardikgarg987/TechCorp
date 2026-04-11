"""
tool_base.py — Base class for all mock tools.
Handles latency simulation, failure injection, and structured logging.
All behaviour driven by config.yaml — nothing hardcoded.
"""
from __future__ import annotations
import asyncio
import logging
import random
import time
from typing import Any

from config_loader import get

logger = logging.getLogger(__name__)


class ToolResult:
    """Standardised tool response envelope."""

    def __init__(
        self,
        tool_name: str,
        success: bool,
        data: Any = None,
        error: str | None = None,
        latency_ms: float = 0,
    ):
        self.tool_name = tool_name
        self.success = success
        self.data = data
        self.error = error
        self.latency_ms = latency_ms

    def to_dict(self) -> dict:
        return {
            "tool": self.tool_name,
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "latency_ms": round(self.latency_ms, 1),
        }

    def __repr__(self) -> str:
        status = "OK" if self.success else f"ERR({self.error})"
        return f"<ToolResult {self.tool_name} {status} {self.latency_ms:.0f}ms>"


class ToolTimeoutError(Exception):
    pass


class ToolFailureError(Exception):
    pass


class BaseTool:
    """
    Abstract base for all mock tools.
    Subclasses implement `_execute(**kwargs) -> Any`.
    """

    def __init__(self, name: str):
        self.name = name
        self._simulate_latency: bool = get("tools.simulate_latency", True)
        self._latency_min: int = get("tools.latency_range_ms", [50, 300])[0]
        self._latency_max: int = get("tools.latency_range_ms", [50, 300])[1]
        self._failure_rate: float = get("tools.failure_rate", 0.05)
        self._timeout: float = get("tools.timeout_seconds", 5.0)

    async def call(self, **kwargs) -> ToolResult:
        """Public entry point — wraps _execute with latency + failure injection."""
        start = time.monotonic()
        log_prefix = f"[{self.name}]"

        # Simulate random failure
        if random.random() < self._failure_rate:
            err = f"Simulated random failure in {self.name}"
            logger.warning(f"{log_prefix} FAILURE injected — {err}")
            elapsed = (time.monotonic() - start) * 1000
            return ToolResult(self.name, False, error=err, latency_ms=elapsed)

        # Simulate latency
        if self._simulate_latency:
            delay = random.uniform(self._latency_min, self._latency_max) / 1000
            await asyncio.sleep(delay)

        # Execute with timeout
        try:
            data = await asyncio.wait_for(
                self._execute(**kwargs),
                timeout=self._timeout,
            )
            elapsed = (time.monotonic() - start) * 1000
            logger.debug(f"{log_prefix} OK — {kwargs} → {elapsed:.0f}ms")
            return ToolResult(self.name, True, data=data, latency_ms=elapsed)

        except asyncio.TimeoutError:
            elapsed = (time.monotonic() - start) * 1000
            err = f"{self.name} timed out after {self._timeout}s"
            logger.error(f"{log_prefix} TIMEOUT — {err}")
            return ToolResult(self.name, False, error=err, latency_ms=elapsed)

        except Exception as exc:
            elapsed = (time.monotonic() - start) * 1000
            err = f"{self.name} raised: {type(exc).__name__}: {exc}"
            logger.error(f"{log_prefix} ERROR — {err}")
            return ToolResult(self.name, False, error=err, latency_ms=elapsed)

    async def _execute(self, **kwargs) -> Any:
        raise NotImplementedError(f"{self.name} must implement _execute()")
