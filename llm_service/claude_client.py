"""
Anthropic Claude provider implementation.

Uses the official anthropic Python SDK with async support.
"""

import time

import anthropic

from llm_service import BaseLLMProvider
from shared.models import LLMProvider, LLMRequest, LLMResponse, MessageRole
from shared.logger import get_logger

logger = get_logger(__name__)


class ClaudeProvider(BaseLLMProvider):
    """
    Calls Anthropic's Messages API.

    Args:
        api_key: Anthropic API key.
        default_model: Model to use when request.model is not specified.
    """

    def __init__(self, api_key: str, default_model: str = "claude-sonnet-4-5") -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._default_model = default_model

    @property
    def provider_name(self) -> str:
        return "claude"

    async def generate_response(self, request: LLMRequest) -> LLMResponse:
        """Generate a response using Anthropic Messages API."""
        model = request.model or self._default_model
        start = time.perf_counter()

        # Build message list – Anthropic does not allow system role in messages[]
        messages: list[dict] = []
        for msg in request.messages:
            if msg.role == MessageRole.SYSTEM:
                continue  # handled via system= param
            messages.append({"role": msg.role.value, "content": msg.content})

        logger.info(
            "Calling Claude",
            extra={
                "call_sid": request.call_sid,
                "model": model,
                "messages_count": len(messages),
            },
        )

        try:
            response = await self._client.messages.create(
                model=model,
                max_tokens=request.max_tokens,
                system=request.system_prompt or anthropic.NOT_GIVEN,
                messages=messages,  # type: ignore[arg-type]
            )

            text = response.content[0].text if response.content else ""
            tokens = (response.usage.input_tokens + response.usage.output_tokens)
            latency = (time.perf_counter() - start) * 1000

            logger.info(
                "Claude response received",
                extra={
                    "call_sid": request.call_sid,
                    "tokens": tokens,
                    "latency_ms": round(latency, 1),
                },
            )

            return LLMResponse(
                call_sid=request.call_sid,
                text=text.strip(),
                provider=LLMProvider.CLAUDE,
                model=model,
                tokens_used=tokens,
                latency_ms=latency,
            )

        except Exception as exc:
            logger.error(
                "Claude API error",
                extra={"call_sid": request.call_sid, "error": str(exc)},
            )
            raise
