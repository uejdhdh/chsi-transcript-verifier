# -*- coding: utf-8 -*-
"""
Data models for transcript parsing.

Defines the core dataclasses used throughout the parser pipeline:
Course, Transcript, and LayoutProfile.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple, Union


@dataclass
class Course:
    """A single course extracted from a transcript.

    Attributes:
        name: Course name (e.g. "高等数学（一）").
        semester: Normalized semester string (e.g. "2022-2023-1").
        credit: Credit hours as a float.
        score: Score — either a numeric grade (float) or letter grade (str).
        category: Course category (e.g. "专业必修课程").
        raw_text: Original line text for debugging.
        confidence: Extraction confidence from 0.0 to 1.0.
    """

    name: str
    semester: Optional[str] = None
    credit: Optional[float] = None
    score: Optional[Union[float, str]] = None
    category: Optional[str] = None
    raw_text: str = ""
    confidence: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to legacy dict format for backward compatibility.

        Returns:
            A dict with keys 'name', 'category', 'score', 'credit', 'semester'
            matching the v1.x format expected by verify.py and fix.py.
        """
        result: Dict[str, Any] = {
            "name": self.name,
            "semester": self.semester,
            "category": self.category,
        }

        # Convert score: float → string (strip .0 for integer scores)
        if self.score is not None:
            if isinstance(self.score, float):
                score_str = str(self.score)
                if score_str.endswith(".0"):
                    score_str = score_str[:-2]
                result["score"] = score_str
            else:
                result["score"] = str(self.score)
        else:
            result["score"] = ""

        # Convert credit: float → string (strip .0 for integer credits)
        if self.credit is not None:
            credit_str = str(self.credit)
            if credit_str.endswith(".0"):
                credit_str = credit_str[:-2]
            result["credit"] = credit_str
        else:
            result["credit"] = ""

        return result


@dataclass
class Transcript:
    """Complete transcript with all courses and metadata.

    Attributes:
        courses: List of extracted Course objects.
        metadata: Arbitrary metadata (school name, page count, layout info, etc.).
        source_file: Path to the source PDF file.
    """

    courses: List[Course] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    source_file: str = ""

    def to_dicts(self) -> List[Dict[str, Any]]:
        """Convert all courses to legacy dict format.

        Returns:
            List of dicts compatible with v1.x verify.py/fix.py.
        """
        return [c.to_dict() for c in self.courses]


@dataclass
class LayoutProfile:
    """Detected layout characteristics of a transcript PDF.

    Attributes:
        columns: Number of detected columns (1-5).
        column_boundaries: List of (x_start, x_end) for each column in points.
        reading_order: How text flows — "column_first", "row_first", or "mixed".
        semester_scope: How semester headers apply — "global", "column", or "mixed".
        detection_confidence: Overall confidence 0.0–1.0 in the detected layout.
        warnings: Human-readable warnings about detection uncertainty.
    """

    columns: int = 1
    column_boundaries: List[Tuple[float, float]] = field(default_factory=list)
    reading_order: str = "column_first"
    semester_scope: str = "global"
    detection_confidence: float = 0.0
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a JSON-friendly dict."""
        return {
            "columns": self.columns,
            "column_boundaries": [
                [round(b[0], 1), round(b[1], 1)] for b in self.column_boundaries
            ],
            "reading_order": self.reading_order,
            "semester_scope": self.semester_scope,
            "detection_confidence": round(self.detection_confidence, 3),
            "warnings": self.warnings,
        }
