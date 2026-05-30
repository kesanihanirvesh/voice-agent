"""
CRM Tool – stub implementation for customer record lookups.

In production this would query Salesforce, HubSpot, or a proprietary
CRM via their REST APIs.  The stub returns realistic-looking data
keyed by caller phone number so the system can be tested end-to-end.
"""

from typing import Any

from shared.models import ToolResult
from shared.logger import get_logger

logger = get_logger(__name__)

# Stub CRM database – replace with real API calls in production
_STUB_CRM: dict[str, dict] = {
    "+12025550100": {
        "name": "Alice Johnson",
        "tier": "Gold",
        "open_tickets": 0,
        "last_order": "Order #8821 – shipped 2 days ago",
    },
    "+12025550101": {
        "name": "Bob Smith",
        "tier": "Silver",
        "open_tickets": 1,
        "last_order": "Order #7744 – delivered last week",
    },
}


class CRMTool:
    """Look up a customer record by phone number."""

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        phone: str = arguments.get("phone", "").strip()

        logger.info("CRM tool invoked", extra={"phone": phone})

        if not phone:
            return ToolResult(
                tool_name="lookup_crm",
                success=False,
                error="No phone number provided.",
            )

        record = _STUB_CRM.get(phone)

        if not record:
            return ToolResult(
                tool_name="lookup_crm",
                success=True,
                data="I don't have an existing account on file for your number.",
            )

        summary = (
            f"I can see you're {record['name']}, a {record['tier']} member. "
            f"{record['last_order']}. "
            f"You have {record['open_tickets']} open support ticket(s)."
        )

        return ToolResult(
            tool_name="lookup_crm",
            success=True,
            data=summary,
        )
