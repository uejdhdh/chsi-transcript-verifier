# -*- coding: utf-8 -*-
"""
Abstract base class for transcript parsers.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models import Transcript


class TranscriptParser(ABC):
    """Abstract interface for PDF transcript parsers.

    All parser implementations must subclass this and implement ``parse()``.
    """

    @abstractmethod
    def parse(self, pdf_path: str) -> Transcript:
        """Parse a PDF transcript file.

        Args:
            pdf_path: Path to the PDF file to parse.

        Returns:
            A ``Transcript`` object containing extracted courses and metadata.

        Raises:
            PDFParseError: If the PDF cannot be read or parsed.
        """
        ...
