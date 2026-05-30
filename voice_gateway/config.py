"""
Environment-based configuration for the Voice Gateway.
All settings are read from environment variables with sensible defaults.
Uses Pydantic BaseSettings for validation and type coercion.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    Prefix env vars with nothing – they map 1:1 to field names (case-insensitive).
    """

    # ---- Server -----------------------------------------------------------
    host: str = Field("0.0.0.0", description="Bind host")
    port: int = Field(8000, description="Bind port")
    debug: bool = Field(False, description="Enable debug mode")
    log_level: str = Field("INFO", description="Log level")

    # ---- Twilio -----------------------------------------------------------
    twilio_account_sid: str = Field("", description="Twilio Account SID")
    twilio_auth_token: str = Field("", description="Twilio Auth Token")
    twilio_phone_number: str = Field("", description="Twilio outbound number")

    # ---- Public base URL (set to ngrok URL for local dev) -----------------
    public_base_url: str = Field(
        "http://localhost:8000",
        description="Publicly reachable base URL for Twilio callbacks",
    )

    # ---- Deepgram ---------------------------------------------------------
    deepgram_api_key: str = Field("", description="Deepgram API key")
    deepgram_model: str = Field("nova-2", description="Deepgram STT model")

    # ---- OpenAI -----------------------------------------------------------
    openai_api_key: str = Field("", description="OpenAI API key")
    openai_model: str = Field("gpt-4o", description="Default OpenAI model")

    # ---- Anthropic / Claude -----------------------------------------------
    anthropic_api_key: str = Field("", description="Anthropic API key")
    anthropic_model: str = Field("claude-sonnet-4-5", description="Default Claude model")

    # ---- Groq -------------------------------------------------------------
    groq_api_key: str = Field("", description="Groq API key")
    groq_model: str = Field("llama-3.3-70b-versatile", description="Default Groq model")

    # ---- LLM defaults -----------------------------------------------------
    default_llm_provider: str = Field("openai", description="'openai' or 'claude'")
    max_response_tokens: int = Field(150, description="Max LLM response tokens")

    # ---- Weather tool (OpenWeatherMap) ------------------------------------
    openweather_api_key: str = Field("", description="OpenWeatherMap API key")

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton settings instance."""
    return Settings()
