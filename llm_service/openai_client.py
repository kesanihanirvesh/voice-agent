"""
OpenAI GPT-4o provider implementation.

Uses the official openai Python SDK with async support.
"""

import time
from typing import Optional

from openai import AsyncOpenAI

from llm_service import BaseLLMProvider
from shared.models import LLMProvider, LLMRequest, LLMResponse, MessageRole
from shared.logger import get_logger

logger = get_logger(__name__)


class OpenAIProvider(BaseLLMProvider):
    """
    Calls OpenAI's Chat Completions API.

    Args:
        api_key: OpenAI API key.
        default_model: Model to use when request.model is not specified.
    """

    def __init__(self, api_key: str, default_model: str = "gpt-4o") -> None:
        self._client = AsyncOpenAI(api_key=api_key)
        self._default_model = default_model

    @property
    def provider_name(self) -> str:
        return "openai"

    async def generate_response(self, request: LLMRequest) -> LLMResponse:
        """Generate a response using OpenAI Chat Completions."""
        model = request.model or self._default_model
        start = time.perf_counter()

        # Build message list expected by OpenAI
        messages: list[dict] = []

        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})

        for msg in request.messages:
            # Map our internal MessageRole enum to OpenAI role strings
            role = msg.role.value  # "user" | "assistant" | "system"
            messages.append({"role": role, "content": msg.content})

        logger.info(
            "Calling OpenAI",
            extra={
                "call_sid": request.call_sid,
                "model": model,
                "messages_count": len(messages),
            },
        )

        try:
            completion = await self._client.chat.completions.create(
                model=model,
                messages=messages,           # type: ignore[arg-type]
                max_tokens=request.max_tokens,
                temperature=request.temperature,
            )

            text = completion.choices[0].message.content or ""
            tokens = completion.usage.total_tokens if completion.usage else 0
            latency = (time.perf_counter() - start) * 1000

            logger.info(
                "OpenAI response received",
                extra={
                    "call_sid": request.call_sid,
                    "tokens": tokens,
                    "latency_ms": round(latency, 1),
                },
            )

            return LLMResponse(
                call_sid=request.call_sid,
                text=text.strip(),
                provider=LLMProvider.OPENAI,
                model=model,
                tokens_used=tokens,
                latency_ms=latency,
            )

        except Exception as exc:
            logger.error(
                "OpenAI API error",
                extra={"call_sid": request.call_sid, "error": str(exc)},
            )
            raise
