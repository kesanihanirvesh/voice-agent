"""
Model Router – selects the correct LLM provider at runtime.

Providers are registered by name.  The router reads the default from
settings but allows per-request overrides via LLMRequest.provider.
"""

from llm_service import BaseLLMProvider
from llm_service.openai_client import OpenAIProvider
from llm_service.claude_client import ClaudeProvider
from llm_service.groq_client import GroqProvider
from shared.models import LLMProvider, LLMRequest, LLMResponse
from shared.logger import get_logger
from voice_gateway.config import get_settings

logger = get_logger(__name__)
settings = get_settings()


class ModelRouter:
    """
    Maintains a registry of LLM providers and dispatches requests.

    Usage:
        router = ModelRouter()
        response = await router.generate(request)
    """

    def __init__(self) -> None:
        self._providers: dict[str, BaseLLMProvider] = {}
        self._default_provider: str = settings.default_llm_provider
        self._register_defaults()

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def _register_defaults(self) -> None:
        """Instantiate and register all configured providers."""
        if settings.openai_api_key:
            self.register(
                LLMProvider.OPENAI,
                OpenAIProvider(
                    api_key=settings.openai_api_key,
                    default_model=settings.openai_model,
                ),
            )
            logger.info("OpenAI provider registered", extra={"model": settings.openai_model})

        if settings.anthropic_api_key:
            self.register(
                LLMProvider.CLAUDE,
                ClaudeProvider(
                    api_key=settings.anthropic_api_key,
                    default_model=settings.anthropic_model,
                ),
            )
            logger.info("Claude provider registered", extra={"model": settings.anthropic_model})

        if settings.groq_api_key:
            self.register(
                LLMProvider.GROQ,
                GroqProvider(
                    api_key=settings.groq_api_key,
                    default_model=settings.groq_model,
                ),
            )
            logger.info("Groq provider registered", extra={"model": settings.groq_model})

    def register(self, provider: LLMProvider, impl: BaseLLMProvider) -> None:
        """Register a provider implementation under the given key."""
        self._providers[provider.value] = impl

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    async def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Route the request to the appropriate provider.

        Falls back to the default provider if the requested one is unavailable.
        """
        provider_key = request.provider.value

        provider = self._providers.get(provider_key)
        if not provider:
            fallback_key = self._default_provider
            logger.warning(
                "Requested provider unavailable, using fallback",
                extra={"requested": provider_key, "fallback": fallback_key},
            )
            provider = self._providers.get(fallback_key)

        if not provider:
            raise RuntimeError(
                f"No LLM provider available. Registered: {list(self._providers.keys())}"
            )

        return await provider.generate_response(request)
