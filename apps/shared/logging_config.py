"""Structured logging configuration using structlog.

This module provides centralized logging configuration for the fund-ai-picker project.
All logs are output in JSON format for easy parsing and analysis.

Usage:
    from shared.logging_config import get_logger

    logger = get_logger(__name__)
    logger.info("event_name", key1="value1", key2="value2")
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from datetime import datetime
from typing import Any

import structlog
from structlog.typing import EventDict, WrappedLogger


def add_timestamp(
    logger: WrappedLogger,
    method_name: str,
    event_dict: EventDict,
) -> EventDict:
    """Add ISO format timestamp to log entries."""
    event_dict["ts"] = datetime.now().isoformat()
    return event_dict


def drop_color_message_key(
    logger: WrappedLogger,
    method_name: str,
    event_dict: EventDict,
) -> EventDict:
    """Remove color_message key if present (for cleaner logs)."""
    event_dict.pop("color_message", None)
    return event_dict


def configure_logging(json_output: bool = True, log_level: str = "INFO") -> None:
    """Configure structlog for the application.

    Args:
        json_output: If True, output JSON formatted logs. If False, use human-readable format.
        log_level: Minimum log level to capture (DEBUG, INFO, WARNING, ERROR, CRITICAL).
    """
    # Set standard library logging level
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, log_level.upper()),
    )

    # Define processors for structlog
    shared_processors: list[Callable[[WrappedLogger, str, EventDict], EventDict]] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
        add_timestamp,
        drop_color_message_key,
    ]

    if json_output:
        # JSON output for production
        processors = shared_processors + [
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ]
    else:
        # Human-readable output for development
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(colors=True),
        ]

    structlog.configure(
        processors=processors,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Get a structured logger instance.

    Args:
        name: Logger name, typically __name__ of the calling module.

    Returns:
        A structlog BoundLogger instance.
    """
    return structlog.get_logger(name)


# Pre-configured logger for convenience
logger = get_logger("fund_ai_picker")
