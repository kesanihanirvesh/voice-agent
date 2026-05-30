"""
Weather Tool – looks up current weather via OpenWeatherMap API.

Falls back to a stub response when no API key is configured so the
system works end-to-end without a real key during development.
"""

import aiohttp
from typing import Any

from shared.models import ToolResult
from shared.logger import get_logger
from voice_gateway.config import get_settings

logger = get_logger(__name__)
settings = get_settings()

OWM_URL = "https://api.openweathermap.org/data/2.5/weather"


class WeatherTool:
    """Fetch current weather for a given city."""

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        city: str = arguments.get("city", "")
        if not city:
            return ToolResult(
                tool_name="get_weather",
                success=False,
                error="No city provided.",
            )

        api_key = settings.openweather_api_key
        if not api_key:
            # Return a realistic stub for development
            logger.warning("No OpenWeatherMap API key – returning stub weather data")
            return ToolResult(
                tool_name="get_weather",
                success=True,
                data=f"The weather in {city} is currently 22°C and partly cloudy.",
            )

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    OWM_URL,
                    params={"q": city, "appid": api_key, "units": "metric"},
                    timeout=aiohttp.ClientTimeout(total=5),
                ) as resp:
                    if resp.status != 200:
                        text = await resp.text()
                        return ToolResult(
                            tool_name="get_weather",
                            success=False,
                            error=f"OWM API error {resp.status}: {text}",
                        )
                    data = await resp.json()

            description: str = data["weather"][0]["description"].capitalize()
            temp: float = data["main"]["temp"]
            feels_like: float = data["main"]["feels_like"]
            summary = (
                f"In {city} it is {temp:.0f}°C, {description}. "
                f"Feels like {feels_like:.0f}°C."
            )
            return ToolResult(tool_name="get_weather", success=True, data=summary)

        except Exception as exc:
            logger.error("Weather tool error", extra={"city": city, "error": str(exc)})
            return ToolResult(
                tool_name="get_weather", success=False, error=str(exc)
            )
