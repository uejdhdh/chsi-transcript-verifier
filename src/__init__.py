# -*- coding: utf-8 -*-
"""
CHSI Transcript Verifier — Universal PDF transcript parsing engine.

Automatically detects layout (columns, reading order, semester scope) and
extracts course information from Chinese university transcript PDFs.
"""

__version__ = "2.0.0"

from src.models import Course, LayoutProfile, Transcript
from src.utils import (
    ConfigError,
    LayoutDetectionError,
    PDFParseError,
    TranscriptError,
    get_logger,
    setup_logging,
)

__all__ = [
    "__version__",
    "Course",
    "Transcript",
    "LayoutProfile",
    "TranscriptError",
    "PDFParseError",
    "LayoutDetectionError",
    "ConfigError",
    "get_logger",
    "setup_logging",
]
