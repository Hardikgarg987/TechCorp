"""
conversation_memory.py — Conversation history management.
The spec requires this as a standalone module.
Core logic lives in SharedContext; this module provides a focused
interface for conversation-only operations, importable independently.
All limits from config.yaml.
"""
from __future__ import annotations
from datetime import datetime, timezone
from config_loader import get


class ConversationMemory:
    """
    Manages a rolling window of conversation turns.
    Used by SharedContext internally and available as a standalone
    importable module per the spec's deliverables requirement.
    """

    def __init__(self):
        self._window: int = get("memory.conversation_window", 10)
        self._turns: list[dict] = []

    def add(self, role: str, content: str) -> None:
        """Append a turn. Trims to window size automatically."""
        self._turns.append({
            "role": role,
            "content": content,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        if len(self._turns) > self._window:
            self._turns = self._turns[-self._window:]

    def get_turns(self) -> list[dict]:
        return list(self._turns)

    def as_text(self) -> str:
        return "\n".join(
            f"{t['role'].upper()}: {t['content']}"
            for t in self._turns
        )

    def clear(self) -> None:
        self._turns = []

    def __len__(self) -> int:
        return len(self._turns)
