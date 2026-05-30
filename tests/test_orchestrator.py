"""
Tests for the AgentOrchestrator.

Run with: pytest tests/ -v
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from agent_orchestrator.orchestrator import AgentOrchestrator
from agent_orchestrator.memory_manager import MemoryManager
from voice_gateway.call_manager import CallManager
from shared.models import (
    CallSession, CallStatus, LLMResponse, LLMProvider, OrchestratorResponse
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def call_manager():
    return CallManager()


@pytest.fixture
def orchestrator(call_manager):
    return AgentOrchestrator(call_manager=call_manager)


@pytest.fixture
def call_sid():
    return "CA_TEST_12345"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_handle_transcript_returns_response(orchestrator, call_sid):
    """Orchestrator should return a non-empty response text."""
    mock_llm_response = LLMResponse(
        call_sid=call_sid,
        text="The weather in London is 15 degrees and cloudy.",
        provider=LLMProvider.OPENAI,
        model="gpt-4o",
        tokens_used=30,
    )

    with patch.object(
        orchestrator._model_router, "generate", AsyncMock(return_value=mock_llm_response)
    ):
        response = await orchestrator.handle_transcript(
            call_sid=call_sid,
            transcript="What is the weather in London?",
        )

    assert isinstance(response, OrchestratorResponse)
    assert response.call_sid == call_sid
    assert len(response.text) > 0


@pytest.mark.asyncio
async def test_farewell_detection(orchestrator, call_sid):
    """Farewell utterances should trigger should_end_call=True."""
    response = await orchestrator.handle_transcript(
        call_sid=call_sid,
        transcript="Goodbye, thanks for your help",
    )
    assert response.should_end_call is True


@pytest.mark.asyncio
async def test_conversation_memory_accumulates(orchestrator, call_sid):
    """Each turn should add to conversation history."""
    mock_llm_response = LLMResponse(
        call_sid=call_sid,
        text="Sure, I can help with that.",
        provider=LLMProvider.OPENAI,
        model="gpt-4o",
    )

    with patch.object(
        orchestrator._model_router, "generate", AsyncMock(return_value=mock_llm_response)
    ):
        await orchestrator.handle_transcript(call_sid=call_sid, transcript="Hello")
        await orchestrator.handle_transcript(call_sid=call_sid, transcript="How are you?")

    memory = orchestrator._memory_manager.get(call_sid)
    assert memory is not None
    # Should have 2 user + 2 assistant messages = 4
    assert memory.message_count == 4


@pytest.mark.asyncio
async def test_weather_tool_triggered(orchestrator, call_sid):
    """Weather keywords should trigger the weather tool."""
    mock_llm_response = LLMResponse(
        call_sid=call_sid,
        text="It is sunny in Paris.",
        provider=LLMProvider.OPENAI,
        model="gpt-4o",
    )
    mock_weather_result = MagicMock()
    mock_weather_result.success = True
    mock_weather_result.data = "Paris: 20°C and sunny."

    with patch.object(
        orchestrator._model_router, "generate", AsyncMock(return_value=mock_llm_response)
    ), patch.object(
        orchestrator._tool_router, "execute", AsyncMock(return_value=mock_weather_result)
    ):
        response = await orchestrator.handle_transcript(
            call_sid=call_sid,
            transcript="What's the weather in Paris?",
        )

    assert len(response.tool_calls) > 0
    assert response.tool_calls[0].name == "get_weather"


@pytest.mark.asyncio
async def test_llm_failure_returns_fallback(orchestrator, call_sid):
    """LLM errors should return a friendly fallback message, not raise."""
    with patch.object(
        orchestrator._model_router,
        "generate",
        AsyncMock(side_effect=RuntimeError("LLM timeout")),
    ):
        response = await orchestrator.handle_transcript(
            call_sid=call_sid,
            transcript="Tell me a joke.",
        )

    assert isinstance(response, OrchestratorResponse)
    assert "sorry" in response.text.lower() or "trouble" in response.text.lower()
