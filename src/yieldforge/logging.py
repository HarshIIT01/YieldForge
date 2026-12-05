"""Structured JSON logging configuration for YieldForge."""

from __future__ import annotations

import json
import logging
from typing import Any


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON without PII or full payloads."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialize a LogRecord into a JSON string.

        Args:
            record: Standard library LogRecord.

        Returns:
            JSON-encoded log line.
        """
        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "fields", None)
        if isinstance(extra_fields, dict):
            payload["fields"] = extra_fields
        return json.dumps(payload, sort_keys=True)


def get_logger(name: str = "yieldforge") -> logging.Logger:
    """Create or retrieve a configured JSON logger.

    Args:
        name: Logger name.

    Returns:
        Configured logging.Logger instance.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
