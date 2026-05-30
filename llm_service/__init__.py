"""
LLM Service – provider abstraction layer.

All concrete LLM clients must implement BaseLLMProvider so the model
router can swap providers at runtime without changing any calling code.
"""

from abc import ABC, abstractmethod
from shared.models import LLMRequest, LLMResponse


class BaseLLMProvider(ABC):
    """
    Abstract base class for LLM providers.

    Subclasses: OpenAIProvider, ClaudeProvider
    """

    @abstractmethod
    async def generate_response(self, request: LLMRequest) -> LLMResponse:
        """
        Generate a text response for the given conversation request.

        Args:
            request: LLMRequest containing messages, system prompt, and config.

        Returns:
            LLMResponse with the generated text and metadata.
        """
        ...

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Human-readable provider name for logging."""
        ...
