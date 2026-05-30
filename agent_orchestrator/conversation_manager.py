"""
Conversation Manager – orchestrates turn-taking and session context.

Responsibilities:
  - Determine whether the AI should respond (debounce rapid speech).
  - Build the full message list to send to the LLM.
  - Detect end-of-call intents.
"""

import asyncio
from typing import Optional

from agent_orchestrator.memory_manager import MemoryManager, MemoryStore
from llm_service.prompts import VOICE_AGENT_SYSTEM_PROMPT
from shared.models import ConversationMessage, LLMRequest, LLMProvider, MessageRole
from shared.logger import get_logger
from voice_gateway.config import get_settings

logger = get_logger(__name__)
settings = get_settings()

# Keywords that suggest the caller wants to end the call
FAREWELL_KEYWORDS = {
    "bye", "goodbye", "hang up", "end call", "that's all",
    "no thanks", "no thank you", "talk later", "talk soon",
}


class ConversationManager:
    """
    Manages the state and logic for a single call's conversation.

    Args:
        call_sid: Twilio CallSid.
        memory_manager: Shared MemoryManager instance.
    """

    def __init__(self, call_sid: str, memory_manager: MemoryManager) -> None:
        self.call_sid = call_sid
        self._memory = memory_manager.get_or_create(call_sid)
        self._processing_lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Message recording
    # ------------------------------------------------------------------

    def record_user_message(self, text: str) -> None:
        """Save a user utterance to memory."""
        self._memory.add_message(MessageRole.USER, text)
        logger.debug(
            "User message recorded",
            extra={"call_sid": self.call_sid, "text": text},
        )

    def record_assistant_message(self, text: str) -> None:
        """Save an assistant response to memory."""
        self._memory.add_message(MessageRole.ASSISTANT, text)

    # ------------------------------------------------------------------
    # LLM request construction
    # ------------------------------------------------------------------

    def build_llm_request(self, system_prompt: Optional[str] = None) -> LLMRequest:
        """
        Build a fully-populated LLMRequest from current conversation memory.
        """
        provider_str = settings.default_llm_provider
        try:
            provider = LLMProvider(provider_str)
        except ValueError:
            provider = LLMProvider.OPENAI

        return LLMRequest(
            call_sid=self.call_sid,
            messages=self._memory.get_messages(),
            system_prompt=system_prompt or VOICE_AGENT_SYSTEM_PROMPT,
            provider=provider,
            max_tokens=settings.max_response_tokens,
        )

    # ------------------------------------------------------------------
    # Intent detection
    # ------------------------------------------------------------------

    def is_farewell(self, text: str) -> bool:
        """Return True if the utterance suggests the caller wants to hang up."""
        lower = text.lower()
        return any(kw in lower for kw in FAREWELL_KEYWORDS)

    # ------------------------------------------------------------------
    # Processing guard
    # ------------------------------------------------------------------

    def is_processing(self) -> bool:
        """True if a response is currently being generated."""
        return self._processing_lock.locked()

    async def acquire_processing_lock(self) -> bool:
        """
        Try to acquire the processing lock (non-blocking).
        Returns False if already processing (caller should discard the input).
        """
        return self._processing_lock.locked() is False and await self._try_acquire()

    async def _try_acquire(self) -> bool:
        try:
            await asyncio.wait_for(self._processing_lock.acquire(), timeout=0.01)
            return True
        except asyncio.TimeoutError:
            return False

    def release_processing_lock(self) -> None:
        """Release the processing lock after response is sent."""
        try:
            self._processing_lock.release()
        except RuntimeError:
            pass  # Already released
