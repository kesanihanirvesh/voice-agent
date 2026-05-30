"""
Tool Router – dispatches tool calls by name to their implementations.

Tools are registered at startup.  The orchestrator calls:
    result = await tool_router.execute("get_weather", {"city": "London"})

New tools are added by implementing a function with signature:
    async def run(arguments: dict) -> ToolResult
and registering it here.
"""

from typing import Any, Callable, Awaitable

from shared.models import ToolResult
from shared.logger import get_logger

logger = get_logger(__name__)

ToolHandler = Callable[[dict[str, Any]], Awaitable[ToolResult]]


class ToolRouter:
    """
    Registry and dispatcher for agent tools.
    """

    def __init__(self) -> None:
        self._tools: dict[str, ToolHandler] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        """Import and register built-in tools."""
        from tools.weather_tool import WeatherTool
        from tools.calendar_tool import CalendarTool
        from tools.crm_tool import CRMTool

        weather = WeatherTool()
        calendar = CalendarTool()
        crm = CRMTool()

        self.register("get_weather", weather.run)
        self.register("book_calendar", calendar.run)
        self.register("lookup_crm", crm.run)

        logger.info("Default tools registered: get_weather, book_calendar, lookup_crm")

    def register(self, name: str, handler: ToolHandler) -> None:
        """Register a tool handler under the given name."""
        self._tools[name] = handler
        logger.debug("Tool registered", extra={"tool": name})

    async def execute(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        """
        Execute a named tool.

        Returns a ToolResult with success=False if the tool is not found
        or raises an exception.
        """
        handler = self._tools.get(name)
        if not handler:
            logger.warning("Unknown tool requested", extra={"tool": name})
            return ToolResult(
                tool_name=name,
                success=False,
                error=f"Tool '{name}' is not registered.",
            )

        try:
            logger.info("Executing tool", extra={"tool": name, "args": arguments})
            result = await handler(arguments)
            logger.info(
                "Tool executed",
                extra={"tool": name, "success": result.success},
            )
            return result
        except Exception as exc:
            logger.error(
                "Tool execution error",
                extra={"tool": name, "error": str(exc)},
            )
            return ToolResult(tool_name=name, success=False, error=str(exc))

    @property
    def available_tools(self) -> list[str]:
        return list(self._tools.keys())
