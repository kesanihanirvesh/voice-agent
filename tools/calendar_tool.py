"""
Calendar Tool – stub implementation for booking appointments.

In production this would connect to Google Calendar, Calendly,
or a proprietary scheduling system.  The stub demonstrates the
interface and returns a realistic response.
"""

import re
from typing import Any
from datetime import datetime, timedelta

from shared.models import ToolResult
from shared.logger import get_logger

logger = get_logger(__name__)


class CalendarTool:
    """Book or check calendar appointments."""

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        query: str = arguments.get("query", "")

        logger.info("Calendar tool invoked", extra={"query": query[:80]})

        # Attempt to extract a date from the query (simple heuristics)
        date_str = self._extract_date_hint(query)

        if not date_str:
            # Default: next available slot = tomorrow at 10am
            tomorrow = datetime.now() + timedelta(days=1)
            date_str = tomorrow.strftime("%A, %B %-d at 10:00 AM")

        summary = (
            f"I've noted a booking request for {date_str}. "
            "You'll receive a confirmation by email shortly."
        )

        return ToolResult(
            tool_name="book_calendar",
            success=True,
            data=summary,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _extract_date_hint(self, text: str) -> str:
        """Very simple date-hint extraction from free text."""
        lower = text.lower()

        if "tomorrow" in lower:
            date = datetime.now() + timedelta(days=1)
            return date.strftime("%A, %B %-d")
        if "today" in lower:
            return datetime.now().strftime("%A, %B %-d")
        if "monday" in lower:
            return "Monday"
        if "tuesday" in lower:
            return "Tuesday"
        if "wednesday" in lower:
            return "Wednesday"
        if "thursday" in lower:
            return "Thursday"
        if "friday" in lower:
            return "Friday"

        # Look for "on the Nth" or "on the 5th" pattern
        match = re.search(r"on the (\d+(?:st|nd|rd|th)?)", lower)
        if match:
            return f"the {match.group(1)} of this month"

        return ""
