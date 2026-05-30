"""
Structured JSON logger for all services.
Provides consistent log format across modules.
"""

import logging
import sys
import json
from datetime import datetime
from typing import Any, Optional


class JSONFormatter(logging.Formatter):
    """Format log records as single-line JSON for easy ingestion by log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        log_obj: dict[str, Any] = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Attach extra fields passed via extra={}
        for key, value in record.__dict__.items():
            if key not in (
                "args", "asctime", "created", "exc_info", "exc_text",
                "filename", "funcName", "id", "levelname", "levelno",
                "lineno", "module", "msecs", "message", "msg",
                "name", "pathname", "process", "processName",
                "relativeCreated", "stack_info", "thread", "threadName",
            ):
                log_obj[key] = value

        if record.exc_info:
            log_obj["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_obj, default=str)


def get_logger(name: str, level: str = "INFO") -> logging.Logger:
    """
    Return a named logger with JSON formatting.

    Usage:
        logger = get_logger(__name__)
        logger.info("Call started", extra={"call_sid": sid})
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        # Already configured – return as-is to avoid duplicate handlers
        return logger

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    return logger
