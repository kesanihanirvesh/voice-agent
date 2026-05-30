"""
Shared Pydantic models used across all services.
Central data contracts to ensure consistency between modules.
"""

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class LLMProvider(str, Enum):
    OPENAI = "openai"
    CLAUDE = "claude"
    GROQ = "groq"


class MessageRole(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class CallStatus(str, Enum):
    INITIATED = "initiated"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class TranscriptType(str, Enum):
    INTERIM = "interim"
    FINAL = "final"


# ---------------------------------------------------------------------------
# Core models
# ---------------------------------------------------------------------------

class ConversationMessage(BaseModel):
    """Single turn in the conversation history."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: dict[str, Any] = Field(default_factory=dict)


class TranscriptEvent(BaseModel):
    """Transcript event produced by Deepgram."""
    call_sid: str
    text: str
    transcript_type: TranscriptType
    confidence: float = 0.0
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    is_final: bool = False


class LLMRequest(BaseModel):
    """Request sent to an LLM provider."""
    call_sid: str
    messages: list[ConversationMessage]
    system_prompt: str = ""
    provider: LLMProvider = LLMProvider.OPENAI
    model: Optional[str] = None
    max_tokens: int = 150          # Keep short for phone conversations
    temperature: float = 0.7


class LLMResponse(BaseModel):
    """Response from an LLM provider."""
    call_sid: str
    text: str
    provider: LLMProvider
    model: str
    tokens_used: int = 0
    latency_ms: float = 0.0


class CallSession(BaseModel):
    """State maintained for a single phone call."""
    call_sid: str
    caller_number: str = ""
    called_number: str = ""
    status: CallStatus = CallStatus.INITIATED
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    conversation_history: list[ConversationMessage] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolCall(BaseModel):
    """Represents a tool invocation requested by the LLM."""
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    """Result returned by a tool."""
    tool_name: str
    success: bool
    data: Any = None
    error: Optional[str] = None


class OrchestratorResponse(BaseModel):
    """Final response assembled by the orchestrator."""
    call_sid: str
    text: str
    should_end_call: bool = False
    tool_calls: list[ToolCall] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
