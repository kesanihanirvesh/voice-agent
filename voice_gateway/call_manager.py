"""
Call Manager – maintains in-memory session state for active calls.

Keyed by Twilio CallSid.  Each CallSession holds conversation history,
caller metadata, and status.  The interface is designed so that the
storage backend can be swapped for Redis without changing callers.
"""

import asyncio
from datetime import datetime
from typing import Optional

from shared.models import CallSession, CallStatus, ConversationMessage, MessageRole
from shared.logger import get_logger

logger = get_logger(__name__)


class CallManager:
    """
    Thread-safe in-memory store of active CallSession objects.

    A single instance is mounted on the FastAPI app state so it is shared
    across all WebSocket connections within the same process.
    """

    def __init__(self) -> None:
        # call_sid -> CallSession
        self._sessions: dict[str, CallSession] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    async def create_session(
        self,
        call_sid: str,
        caller_number: str = "",
        called_number: str = "",
    ) -> CallSession:
        """Create and store a new CallSession."""
        async with self._lock:
            if call_sid in self._sessions:
                logger.warning("Session already exists", extra={"call_sid": call_sid})
                return self._sessions[call_sid]

            session = CallSession(
                call_sid=call_sid,
                caller_number=caller_number,
                called_number=called_number,
                status=CallStatus.IN_PROGRESS,
            )
            self._sessions[call_sid] = session
            logger.info(
                "Call session created",
                extra={"call_sid": call_sid, "caller": caller_number},
            )
            return session

    async def get_session(self, call_sid: str) -> Optional[CallSession]:
        """Return the session for a given call or None."""
        return self._sessions.get(call_sid)

    async def update_status(self, call_sid: str, status: CallStatus) -> None:
        """Update call status."""
        session = self._sessions.get(call_sid)
        if session:
            session.status = status
            session.updated_at = datetime.utcnow()
            logger.info(
                "Call status updated",
                extra={"call_sid": call_sid, "status": status},
            )

    async def end_session(self, call_sid: str) -> None:
        """Mark session as completed (keep briefly for post-call logging)."""
        async with self._lock:
            session = self._sessions.get(call_sid)
            if session:
                session.status = CallStatus.COMPLETED
                session.updated_at = datetime.utcnow()
                logger.info("Call session ended", extra={"call_sid": call_sid})

    async def remove_session(self, call_sid: str) -> None:
        """Remove session from memory entirely."""
        async with self._lock:
            self._sessions.pop(call_sid, None)
            logger.debug("Call session removed", extra={"call_sid": call_sid})

    # ------------------------------------------------------------------
    # Conversation history helpers
    # ------------------------------------------------------------------

    async def add_message(
        self, call_sid: str, role: MessageRole, content: str
    ) -> None:
        """Append a message to the session's conversation history."""
        session = self._sessions.get(call_sid)
        if not session:
            logger.warning(
                "add_message: session not found", extra={"call_sid": call_sid}
            )
            return
        msg = ConversationMessage(role=role, content=content)
        session.conversation_history.append(msg)
        session.updated_at = datetime.utcnow()

    async def get_history(self, call_sid: str) -> list[ConversationMessage]:
        """Return conversation history for a session."""
        session = self._sessions.get(call_sid)
        return session.conversation_history if session else []

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    @property
    def active_count(self) -> int:
        return sum(
            1
            for s in self._sessions.values()
            if s.status == CallStatus.IN_PROGRESS
        )
