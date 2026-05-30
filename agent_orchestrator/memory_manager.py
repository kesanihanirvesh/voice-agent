"""
Memory Manager – stores and retrieves per-call conversation context.

Currently in-memory.  The interface is intentionally thin so that a
Redis-backed implementation can be dropped in without changing callers.

Design:
  - One MemoryStore per call (keyed by call_sid).
  - Maintains a sliding window of the last N messages to stay within
    LLM context limits.
  - Stores arbitrary key/value metadata (caller name, intent, etc.).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from shared.models import ConversationMessage, MessageRole
from shared.logger import get_logger

logger = get_logger(__name__)

# Maximum number of conversation turns to retain in the window.
# Keeping this small reduces LLM latency and cost for phone conversations.
DEFAULT_WINDOW_SIZE = 20


class MemoryStore:
    """
    Conversation memory for a single call.

    Args:
        call_sid: Twilio CallSid that owns this memory.
        window_size: Max messages retained in the sliding window.
    """

    def __init__(self, call_sid: str, window_size: int = DEFAULT_WINDOW_SIZE) -> None:
        self.call_sid = call_sid
        self._window_size = window_size
        self._messages: list[ConversationMessage] = []
        self._context: dict[str, Any] = {}
        self.created_at = datetime.utcnow()

    # ------------------------------------------------------------------
    # Message management
    # ------------------------------------------------------------------

    def add_message(self, role: MessageRole, content: str) -> None:
        """Append a message and trim the window if needed."""
        msg = ConversationMessage(role=role, content=content)
        self._messages.append(msg)
        # Trim oldest messages to stay within window
        if len(self._messages) > self._window_size:
            removed = len(self._messages) - self._window_size
            self._messages = self._messages[removed:]
            logger.debug(
                "Memory window trimmed",
                extra={"call_sid": self.call_sid, "removed": removed},
            )

    def get_messages(self) -> list[ConversationMessage]:
        """Return the current message window (oldest first)."""
        return list(self._messages)

    def clear_messages(self) -> None:
        """Wipe conversation history (keep context metadata)."""
        self._messages.clear()

    # ------------------------------------------------------------------
    # Context / metadata
    # ------------------------------------------------------------------

    def set_context(self, key: str, value: Any) -> None:
        """Store arbitrary metadata for this call."""
        self._context[key] = value

    def get_context(self, key: str, default: Any = None) -> Any:
        """Retrieve stored metadata."""
        return self._context.get(key, default)

    def get_all_context(self) -> dict[str, Any]:
        return dict(self._context)

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    @property
    def message_count(self) -> int:
        return len(self._messages)


class MemoryManager:
    """
    Factory and registry for MemoryStore instances.

    One MemoryManager is shared across all calls (app-level singleton).
    """

    def __init__(self, window_size: int = DEFAULT_WINDOW_SIZE) -> None:
        self._stores: dict[str, MemoryStore] = {}
        self._window_size = window_size

    def get_or_create(self, call_sid: str) -> MemoryStore:
        """Return existing store or create a new one."""
        if call_sid not in self._stores:
            self._stores[call_sid] = MemoryStore(
                call_sid=call_sid, window_size=self._window_size
            )
            logger.debug("Memory store created", extra={"call_sid": call_sid})
        return self._stores[call_sid]

    def get(self, call_sid: str) -> Optional[MemoryStore]:
        """Return store if it exists, else None."""
        return self._stores.get(call_sid)

    def remove(self, call_sid: str) -> None:
        """Delete memory store after call ends."""
        self._stores.pop(call_sid, None)
        logger.debug("Memory store removed", extra={"call_sid": call_sid})

    @property
    def active_count(self) -> int:
        return len(self._stores)
