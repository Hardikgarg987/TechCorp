"""
tracing_utils.py — Tracing helpers for Langfuse Python SDK v3/v4 (OTEL-based).

Verified API surface (from official docs):
  - get_client().start_as_current_observation(as_type, name, input)  → context manager → span
  - span.update(output, metadata)          → update THIS span
  - span.update_trace(input, output, ...)  → update the root TRACE
  - get_client().flush()                   → flush queue

Methods that do NOT exist in v3/v4 and must NOT be used:
  - client.trace(...)
  - client.update_current_trace(...)       ← caused the AttributeError
  - client.update_current_observation(...) ← also doesn't exist
  - span.end() / span.event() / span.generation()
"""
from __future__ import annotations
import logging
from contextlib import contextmanager
from typing import Any

from monitoring.langfuse_config import get_client

logger = logging.getLogger(__name__)

# Module-level root span reference — set inside investigation_trace()
_root_span = None


@contextmanager
def investigation_trace(name: str, query: str, metadata: dict | None = None):
    """
    Top-level context manager — wraps one full investigation in a Langfuse span.
    The span becomes the root of the trace tree.

    Usage in main.py:
        with investigation_trace("investigation:scenario3", query, {...}):
            response = await orchestrator.invoke(...)
    """
    global _root_span
    client = get_client()
    with client.start_as_current_observation(
        as_type="span",
        name=name,
        input=query[:500],
    ) as span:
        _root_span = span
        try:
            # update_trace() on the root span sets trace-level metadata
            span.update_trace(
                name=name,
                input={"query": query[:500]},
                metadata=_flatten_metadata(metadata or {}),
            )
        except Exception:
            pass  # never let tracing crash the app
        try:
            yield span
        finally:
            _root_span = None


@contextmanager
def agent_span(name: str, input_data: Any):
    """Context manager for a single agent invocation span."""
    client = get_client()
    with client.start_as_current_observation(
        as_type="span",
        name=f"agent:{name}",
        input=str(input_data)[:400],
    ) as span:
        yield span


@contextmanager
def tool_generation(tool_name: str, inputs: dict):
    """Context manager for a tool call (logged as a generation)."""
    client = get_client()
    with client.start_as_current_observation(
        as_type="generation",
        name=f"tool:{tool_name}",
        input=str(inputs)[:300],
    ) as gen:
        yield gen


def log_tool_result(tool_name: str, result: Any, latency_ms: float, success: bool) -> None:
    """Record a tool call result on the root span as metadata."""
    _update_root_span_metadata({
        f"tool_{tool_name}_success": str(success),
        f"tool_{tool_name}_latency_ms": str(round(latency_ms, 1)),
    })


def log_decision(decision: str, reasoning: str, made_by: str) -> None:
    """Record a key orchestrator decision on the root trace."""
    _update_root_trace({
        "last_decision": decision[:200],
        "last_decision_by": made_by,
        "last_reasoning": reasoning[:300],
    })


def log_conflict(source_a: str, source_b: str, description: str) -> None:
    """Record a detected conflict on the root span."""
    _update_root_span_metadata({
        "conflict_source_a": source_a,
        "conflict_source_b": source_b,
        "conflict_description": description[:300],
    })


def log_escalation(ticket_id: str, reason: str, priority: str) -> None:
    """Record escalation details on the root trace."""
    _update_root_trace({
        "escalation_ticket_id": ticket_id,
        "escalation_priority": priority,
        "escalation_reason": reason[:300],
    })


def log_error(agent: str, error: str, context: dict | None = None) -> None:
    """Record an error on the root span."""
    _update_root_span_metadata({
        "error_agent": agent,
        "error_message": error[:300],
    })


def update_trace_output(output: str, metadata: dict | None = None) -> None:
    """Set the final output on the root trace once investigation completes."""
    global _root_span
    if _root_span is not None:
        try:
            _root_span.update(output=output[:500])
            if metadata:
                _root_span.update_trace(
                    output={"response": output[:500]},
                    metadata=_flatten_metadata(metadata),
                )
        except Exception as e:
            logger.debug(f"[Langfuse] update_trace_output failed (non-fatal): {e}")


def flush() -> None:
    """Flush all pending Langfuse events."""
    try:
        get_client().flush()
    except Exception:
        pass


# ── Internal helpers ──────────────────────────────────────────────────────────

def _update_root_trace(metadata: dict) -> None:
    """Update trace-level metadata via the root span's update_trace()."""
    global _root_span
    if _root_span is not None:
        try:
            _root_span.update_trace(metadata=_flatten_metadata(metadata))
        except Exception as e:
            logger.debug(f"[Langfuse] update_trace failed (non-fatal): {e}")


def _update_root_span_metadata(metadata: dict) -> None:
    """Update the root span's own metadata."""
    global _root_span
    if _root_span is not None:
        try:
            _root_span.update(metadata=_flatten_metadata(metadata))
        except Exception as e:
            logger.debug(f"[Langfuse] span.update failed (non-fatal): {e}")


def _flatten_metadata(d: dict) -> dict[str, str]:
    """
    Langfuse v4 requires metadata values as dict[str, str] with values <= 200 chars.
    """
    return {str(k): str(v)[:200] for k, v in d.items()}
