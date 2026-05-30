"""
Tests for tool implementations.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from tools.weather_tool import WeatherTool
from tools.calendar_tool import CalendarTool
from tools.crm_tool import CRMTool


# ---------------------------------------------------------------------------
# Weather
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_weather_stub_when_no_api_key():
    """Without an API key, weather tool should return a stub result."""
    tool = WeatherTool()
    result = await tool.run({"city": "Tokyo"})
    assert result.success is True
    assert "Tokyo" in result.data


@pytest.mark.asyncio
async def test_weather_missing_city():
    tool = WeatherTool()
    result = await tool.run({})
    assert result.success is False
    assert result.error is not None


@pytest.mark.asyncio
async def test_weather_with_api_key():
    """Simulate a successful OWM API response."""
    tool = WeatherTool()
    fake_response = {
        "weather": [{"description": "clear sky"}],
        "main": {"temp": 25.3, "feels_like": 24.0},
    }
    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(return_value=fake_response)
    mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_resp.__aexit__ = AsyncMock(return_value=False)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=mock_resp)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    with patch("tools.weather_tool.settings") as mock_settings, \
         patch("tools.weather_tool.aiohttp.ClientSession", return_value=mock_session):
        mock_settings.openweather_api_key = "fake_key"
        result = await tool.run({"city": "Sydney"})

    assert result.success is True
    assert "25" in result.data


# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_calendar_books_appointment():
    tool = CalendarTool()
    result = await tool.run({"query": "Book a meeting for tomorrow at 2pm"})
    assert result.success is True
    assert "tomorrow" in result.data.lower() or "confirmation" in result.data.lower()


@pytest.mark.asyncio
async def test_calendar_defaults_when_no_date():
    tool = CalendarTool()
    result = await tool.run({"query": "I need to schedule something"})
    assert result.success is True
    assert len(result.data) > 0


# ---------------------------------------------------------------------------
# CRM
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_crm_known_customer():
    tool = CRMTool()
    result = await tool.run({"phone": "+12025550100"})
    assert result.success is True
    assert "Alice" in result.data


@pytest.mark.asyncio
async def test_crm_unknown_customer():
    tool = CRMTool()
    result = await tool.run({"phone": "+19999999999"})
    assert result.success is True
    assert "don't have" in result.data.lower() or "no" in result.data.lower()


@pytest.mark.asyncio
async def test_crm_no_phone():
    tool = CRMTool()
    result = await tool.run({})
    assert result.success is False
