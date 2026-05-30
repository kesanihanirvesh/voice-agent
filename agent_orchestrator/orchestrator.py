"""
Agent Orchestrator – central coordinator for each call's AI pipeline.

Flow per user utterance:
  1. Receive final transcript from WebSocket handler.
  2. Record user message in conversation memory.
  3. Detect tool intents in the transcript (simple keyword matching).
  4. Execute any tool calls.
  5. Build LLM request (with tool results injected into context).
  6. Call LLM via ModelRouter.
  7. Record assistant response in memory.
  8. Return OrchestratorResponse to WebSocket handler.

The orchestrator is decoupled from Twilio – it only knows about
transcripts, LLM responses, and tool results.
"""

import asyncio
import re
from typing import Optional

from agent_orchestrator.conversation_manager import ConversationManager
from agent_orchestrator.memory_manager import MemoryManager
from agent_orchestrator.tool_router import ToolRouter
from llm_service.model_router import ModelRouter
from llm_service.prompts import TOOL_AWARE_SYSTEM_PROMPT, FAREWELL_PHRASES
from voice_gateway.call_manager import CallManager
from shared.models import (
    MessageRole,
    OrchestratorResponse,
    ToolCall,
)
from shared.logger import get_logger

logger = get_logger(__name__)


class AgentOrchestrator:
    """
    App-level singleton that handles transcripts for all active calls.

    Args:
        call_manager: Shared CallManager for session lookup.
    """

    def __init__(self, call_manager: CallManager) -> None:
        self._call_manager = call_manager
        self._memory_manager = MemoryManager()
        self._model_router = ModelRouter()
        self._tool_router = ToolRouter()

        # One ConversationManager per call; created lazily
        self._conversations: dict[str, ConversationManager] = {}

    # ------------------------------------------------------------------
    # Public API called by WebSocketHandler
    # ------------------------------------------------------------------

    async def handle_transcript(
        self, call_sid: str, transcript: str
    ) -> OrchestratorResponse:
        """
        Process a final transcript and return the response text.

        Args:
            call_sid: Twilio CallSid.
            transcript: The caller's spoken words (final transcript).

        Returns:
            OrchestratorResponse with the text to speak to the caller.
        """
        conv = self._get_or_create_conversation(call_sid)

        # Discard input while previous response is still being generated
        if conv.is_processing():
            logger.debug(
                "Dropping transcript – still processing",
                extra={"call_sid": call_sid},
            )
            return OrchestratorResponse(
                call_sid=call_sid,
                text="Sorry, one moment please.",
            )

        # Record what the caller said
        conv.record_user_message(transcript)

        # Detect farewell intent
        if conv.is_farewell(transcript):
            farewell = FAREWELL_PHRASES[0]
            conv.record_assistant_message(farewell)
            return OrchestratorResponse(
                call_sid=call_sid,
                text=farewell,
                should_end_call=True,
            )

        # ---- Tool detection ----------------------------------------
        tool_calls, enriched_context = await self._handle_tools(call_sid, transcript)

        # ---- LLM call ----------------------------------------------
        llm_request = conv.build_llm_request(
            system_prompt=TOOL_AWARE_SYSTEM_PROMPT if tool_calls else None
        )

        # Inject tool results into the last user message context
        if enriched_context:
            # Append tool results as additional context in the user message
            last_msg = llm_request.messages[-1]
            last_msg.content = f"{last_msg.content}\n\n[Tool results: {enriched_context}]"

        try:
            llm_response = await self._model_router.generate(llm_request)
            response_text = llm_response.text

            logger.info(
                "LLM response generated",
                extra={
                    "call_sid": call_sid,
                    "provider": llm_response.provider,
                    "tokens": llm_response.tokens_used,
                    "latency_ms": llm_response.latency_ms,
                },
            )
        except Exception as exc:
            logger.error(
                "LLM generation failed",
                extra={"call_sid": call_sid, "error": str(exc)},
            )
            response_text = "I'm sorry, I had trouble generating a response. Could you repeat that?"

        conv.record_assistant_message(response_text)

        return OrchestratorResponse(
            call_sid=call_sid,
            text=response_text,
            tool_calls=tool_calls,
        )

    # ------------------------------------------------------------------
    # Tool detection and execution
    # ------------------------------------------------------------------

    async def _handle_tools(
        self, call_sid: str, transcript: str
    ) -> tuple[list[ToolCall], str]:
        """
        Simple keyword-based tool intent detection.

        Returns: (list of ToolCall objects, combined result string for context)
        """
        lower = transcript.lower()
        tool_calls: list[ToolCall] = []
        results: list[str] = []

        # ---- Weather --------------------------------------------------
        weather_match = re.search(
            r"weather\s+(?:in|for|at)?\s*([a-zA-Z\s]+)", lower
        )
        if weather_match:
            city = weather_match.group(1).strip().title()
            tc = ToolCall(name="get_weather", arguments={"city": city})
            tool_calls.append(tc)
            result = await self._tool_router.execute("get_weather", {"city": city})
            if result.success:
                results.append(str(result.data))

        # ---- Calendar booking ----------------------------------------
        if any(kw in lower for kw in ["book", "schedule", "appointment", "meeting"]):
            tc = ToolCall(name="book_calendar", arguments={"query": transcript})
            tool_calls.append(tc)
            result = await self._tool_router.execute(
                "book_calendar", {"query": transcript}
            )
            if result.success:
                results.append(str(result.data))

        # ---- CRM lookup ----------------------------------------------
        if any(kw in lower for kw in ["my account", "my order", "customer", "lookup"]):
            session = await self._call_manager.get_session(call_sid)
            caller_number = session.caller_number if session else ""
            tc = ToolCall(name="lookup_crm", arguments={"phone": caller_number})
            tool_calls.append(tc)
            result = await self._tool_router.execute(
                "lookup_crm", {"phone": caller_number}
            )
            if result.success:
                results.append(str(result.data))

        return tool_calls, "; ".join(results)

    # ------------------------------------------------------------------
    # Conversation management
    # ------------------------------------------------------------------

    def _get_or_create_conversation(self, call_sid: str) -> ConversationManager:
        """Return existing ConversationManager or create a new one."""
        if call_sid not in self._conversations:
            self._conversations[call_sid] = ConversationManager(
                call_sid=call_sid,
                memory_manager=self._memory_manager,
            )
        return self._conversations[call_sid]

    def remove_conversation(self, call_sid: str) -> None:
        """Clean up after call ends."""
        self._conversations.pop(call_sid, None)
        self._memory_manager.remove(call_sid)
