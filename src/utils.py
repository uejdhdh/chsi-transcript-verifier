# -*- coding: utf-8 -*-
"""
Utility module — exception hierarchy and logging configuration.

All public-facing modules should use:
    from src.utils import get_logger
    logger = get_logger()
"""

from __future__ import annotations

import logging
from typing import Optional


# ---------------------------------------------------------------------------
# Exception hierarchy
# ---------------------------------------------------------------------------


class TranscriptError(Exception):
    """Base exception for all transcript processing errors."""

    pass


class PDFParseError(TranscriptError):
    """Raised when PDF parsing fails (corrupt file, unsupported format, etc.)."""

    pass


class LayoutDetectionError(TranscriptError):
    """Raised when automatic layout detection fails with low confidence."""

    pass


class ConfigError(TranscriptError):
    """Raised when a JSON layout config is invalid or missing required fields."""

    pass


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

_logger: Optional[logging.Logger] = None


def get_logger() -> logging.Logger:
    """Return the package-level logger, creating it if necessary.

    Returns:
        A ``logging.Logger`` instance named ``"chsi_transcript_verifier"``.
    """
    global _logger
    if _logger is None:
        _logger = logging.getLogger("chsi_transcript_verifier")
    return _logger


def setup_logging(
    verbose: bool = False, quiet: bool = False
) -> logging.Logger:
    """Configure and return the package logger.

    Args:
        verbose: If True, set level to DEBUG.
        quiet: If True, set level to ERROR (takes precedence over verbose).

    Returns:
        Configured logger instance.

    Examples:
        >>> logger = setup_logging(verbose=True)
        >>> logger.debug("Layout detection starting...")
    """
    logger = get_logger()

    if quiet:
        logger.setLevel(logging.ERROR)
    elif verbose:
        logger.setLevel(logging.DEBUG)
    else:
        logger.setLevel(logging.INFO)

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%H:%M:%S",
            )
        )
        logger.addHandler(handler)

    return logger
