"""
Groq LLM provider implementation.

Uses the official groq Python SDK (pip install groq).

Recommended models for low-latency voice:
  - llama-3.3-70b-versatile   (best quality)
  - llama-3.1-8b-instant      (fastest – ideal for phone conversations)
  - mixtral-8x7b-32768        (balanced)
"""

import time

from groq import AsyncGroq

from llm_service import BaseLLMProvider
from shared.models import LLMProvider, LLMRequest, LLMResponse
from shared.logger import get_logger

logger = get_logger(__name__)


class GroqProvider(BaseLLMProvider):
    """
    Calls Groq's inference API using the official groq SDK.

    Groq's hardware delivers extremely low latency which is ideal for
    real-time voice applications.

    Args:
        api_key: Groq API key (from console.groq.com).
        default_model: Groq model to use when request.model is not set.
    """

    def __init__(
        self,
        api_key: str,
        default_model: str = "llama-3.3-70b-versatile",
    ) -> None:
        self._client = AsyncGroq(api_key=api_key)
        self._default_model = default_model

    @property
    def provider_name(self) -> str:
        return "groq"

    async def generate_response(self, request: LLMRequest) -> LLMResponse:
        """Generate a response using Groq's inference API."""
        model = request.model or self._default_model
        start = time.perf_counter()

        # Build message list
        messages: list[dict] = []

        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})

        for msg in request.messages:
            messages.append({"role": msg.role.value, "content": msg.content})

        logger.info(
            "Calling Groq",
            extra={
                "call_sid": request.call_sid,
                "model": model,
                "messages_count": len(messages),
            },
        )

        try:
            completion = await self._client.chat.completions.create(
                model=model,
                messages=messages,          # type: ignore[arg-type]
                max_tokens=request.max_tokens,
                temperature=request.temperature,
            )

            text = completion.choices[0].message.content or ""
            tokens = completion.usage.total_tokens if completion.usage else 0
            latency = (time.perf_counter() - start) * 1000

            logger.info(
                "Groq response received",
                extra={
                    "call_sid": request.call_sid,
                    "model": model,
                    "tokens": tokens,
                    "latency_ms": round(latency, 1),
                },
            )

            return LLMResponse(
                call_sid=request.call_sid,
                text=text.strip(),
                provider=LLMProvider.GROQ,
                model=model,
                tokens_used=tokens,
                latency_ms=latency,
            )

        except Exception as exc:
            logger.error(
                "Groq API error",
                extra={"call_sid": request.call_sid, "error": str(exc)},
            )
            raise
