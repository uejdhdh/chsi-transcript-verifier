# -*- coding: utf-8 -*-
"""
Semester detector — regex-based semester header recognition and scope inference.

Maintains a configurable library of regex patterns that match common Chinese
and English semester header formats, normalizing them to a standard
"YYYY-YYYY-N" format. Also infers whether semester headers apply globally
(across all columns) or per-column.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from src.utils import get_logger

logger = get_logger()

# ---------------------------------------------------------------------------
# Chinese numeral mapping
# ---------------------------------------------------------------------------

_CN_DIGITS: Dict[str, int] = {
    "一": 1, "二": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8,
    "1": 1, "2": 2, "3": 3, "4": 4,
    "5": 5, "6": 6, "7": 7, "8": 8,
}

_CN_SEASONS: Dict[str, int] = {
    "春": 2,  # Spring semester = 2nd half of academic year
    "夏": 2,  # Summer = 2nd
    "秋": 1,  # Autumn semester = 1st half
    "冬": 1,  # Winter = 1st
}


# ---------------------------------------------------------------------------
# Default semester patterns
# ---------------------------------------------------------------------------

# Each pattern is a (regex, normalizer) tuple.
# The regex must have named groups: year1, year2, sem_num (or be normalizable).
# The normalizer is a function taking the match object and returning
# the normalized "YYYY-YYYY-N" string, or None.

def _normalize_year_range(m: re.Match) -> str:
    """Normalize pattern: 2022-2023学年 第1学期"""
    y1 = m.group("year1")
    y2 = m.group("year2")
    sem = _CN_DIGITS.get(m.group("sem_cn"), int(m.group("sem_cn")))
    return f"{y1}-{y2}-{sem}"


def _normalize_year_range_digit(m: re.Match) -> str:
    """Normalize pattern: 2022-2023-1"""
    y1 = m.group("year1")
    y2 = m.group("year2")
    sem = int(m.group("sem_num"))
    return f"{y1}-{y2}-{sem}"


def _normalize_season(m: re.Match) -> str:
    """Normalize pattern: 2022-2023学年春季学期"""
    y1 = m.group("year1")
    y2 = m.group("year2")
    season = m.group("season")
    sem = _CN_SEASONS.get(season, 1)
    return f"{y1}-{y2}-{sem}"


def _normalize_standalone_sem(m: re.Match) -> str:
    """Normalize pattern: 第一学期 (needs year context from previous headers)."""
    # Returns a special marker that requires context resolution
    sem = _CN_DIGITS.get(m.group("sem_cn"), int(m.group("sem_cn")))
    return f"____-____-{sem}"


def _normalize_en(m: re.Match) -> str:
    """Normalize English pattern: 2022-2023, 1st Semester"""
    y1 = m.group("year1")
    y2 = m.group("year2")
    sem = int(m.group("sem_num"))
    return f"{y1}-{y2}-{sem}"


def _normalize_en_simple(m: re.Match) -> str:
    """Normalize English simple: Semester 1"""
    sem = int(m.group("sem_num"))
    return f"____-____-{sem}"


# Ordered list of (compiled_regex, normalizer_function, description)
# Order matters — more specific patterns tried first.
DEFAULT_SEMESTER_PATTERNS: List[Tuple[re.Pattern, Any, str]] = [
    (
        re.compile(
            r"(?P<year1>\d{4})[-–](?P<year2>\d{4})学年\s*第\s*(?P<sem_cn>[一二三1-8])\s*学期"
        ),
        _normalize_year_range,
        "2022-2023学年 第1学期",
    ),
    (
        re.compile(
            r"(?P<year1>\d{4})[-–](?P<year2>\d{4})[-–](?P<sem_num>[12])"
        ),
        _normalize_year_range_digit,
        "2022-2023-1",
    ),
    (
        re.compile(
            r"(?P<year1>\d{4})[-–](?P<year2>\d{4})学年\s*(?P<season>[春夏秋冬])季学期"
        ),
        _normalize_season,
        "2022-2023学年春季学期",
    ),
    (
        re.compile(
            r"(?P<year1>\d{4})[-–](?P<year2>\d{4}),\s*(?P<sem_num>\d)(?:st|nd|rd|th)\s+Semester"
        ),
        _normalize_en,
        "2022-2023, 1st Semester",
    ),
    (
        re.compile(
            r"第\s*(?P<sem_cn>[一二三四五六七八12345678])\s*学期"
        ),
        _normalize_standalone_sem,
        "第一学期",
    ),
    (
        re.compile(
            r"Semester\s+(?P<sem_num>\d)"
        ),
        _normalize_en_simple,
        "Semester 1",
    ),
    (
        re.compile(
            r"(?P<year1>\d{4})[-–](?P<year2>\d{4})\s+学年\s*$"
        ),
        lambda m: f"{m.group('year1')}-{m.group('year2')}-?",  # Year-only marker
        "2022-2023 学年",
    ),
]


# ---------------------------------------------------------------------------
# SemesterDetector class
# ---------------------------------------------------------------------------


class SemesterDetector:
    """Configurable semester header detector.

    Attributes:
        patterns: List of (regex, normalizer, description) tuples.
        last_year_context: The most recently seen year-range string
            (e.g. "2022-2023"), used to resolve standalone semester numbers.
    """

    def __init__(
        self,
        patterns: Optional[List[Tuple[re.Pattern, Any, str]]] = None,
    ):
        """Initialize the detector.

        Args:
            patterns: Optional custom pattern list. Uses defaults if None.
        """
        self.patterns = patterns or DEFAULT_SEMESTER_PATTERNS
        self.last_year_context: Optional[str] = None

    def detect(self, line_text: str) -> Optional[str]:
        """Try to detect a semester header in a line of text.

        Args:
            line_text: The text of one line from the PDF.

        Returns:
            Normalized semester string (e.g. "2022-2023-1") or None if
            no semester pattern matched.
        """
        if not line_text or len(line_text.strip()) < 3:
            return None

        text = line_text.strip()

        for pattern, normalizer, _desc in self.patterns:
            m = pattern.search(text)
            if m:
                try:
                    result = normalizer(m)
                    if result is None:
                        continue

                    # Resolve standalone semester numbers with year context
                    if result.startswith("____-____-"):
                        sem_part = result.rsplit("-", 1)[-1]
                        if self.last_year_context:
                            result = f"{self.last_year_context}-{sem_part}"
                        else:
                            # Can't resolve — store as incomplete
                            logger.debug(
                                "Standalone semester '%s' has no year context",
                                result,
                            )
                            return None

                    # Update year context for future standalone semesters
                    if "-" in result:
                        parts = result.split("-")
                        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                            self.last_year_context = f"{parts[0]}-{parts[1]}"

                    logger.debug("Detected semester: %s ← '%s'", result, text[:60])
                    return result

                except (IndexError, ValueError, AttributeError) as e:
                    logger.debug(
                        "Semester normalization failed for '%s': %s", text[:60], e
                    )
                    continue

        return None

    def reset(self) -> None:
        """Reset the year context (e.g. between unrelated PDFs)."""
        self.last_year_context = None


# ---------------------------------------------------------------------------
# Module-level convenience function
# ---------------------------------------------------------------------------


def detect_semester(
    line_text: str, detector: Optional[SemesterDetector] = None
) -> Optional[str]:
    """Convenience function to detect a semester in a line.

    Args:
        line_text: Line text to scan.
        detector: Optional pre-configured detector. Created on first call if None.

    Returns:
        Normalized semester string or None.
    """
    if detector is None:
        detector = _default_detector
    return detector.detect(line_text)


_default_detector: SemesterDetector = SemesterDetector()


# ---------------------------------------------------------------------------
# Semester scope inference
# ---------------------------------------------------------------------------


def infer_semester_scope(
    courses_per_column: Dict[int, List[Dict[str, Any]]],
) -> str:
    """Infer whether semester headers apply globally or per-column.

    Examines courses grouped by column number. If columns 2+ consistently
    lack their own semester headers (i.e., all courses in those columns
    inherited their semester from column 1), the scope is ``"global"``.
    If each column has its own independent headers, it's ``"column"``.
    Mixed behavior across pages yields ``"mixed"``.

    Args:
        courses_per_column: Dict mapping column number (1-based) to a list
            of course dicts, each with at least a ``semester`` key.

    Returns:
        One of "global", "column", or "mixed".
    """
    if len(courses_per_column) <= 1:
        return "global"

    # Check if col 2+ have courses with different semesters than col 1
    # If col 1 has sequential semester changes but col 2/3 don't reset,
    # it's "global" inheritance.

    col1_sems: List[str] = [
        c["semester"]
        for c in courses_per_column.get(1, [])
        if c.get("semester")
    ]

    if not col1_sems:
        return "global"

    # Count semester transitions in each column
    transitions: Dict[int, int] = {}
    for col_num, courses in courses_per_column.items():
        sems = [c.get("semester", "") for c in courses if c.get("semester")]
        transitions[col_num] = sum(
            1 for i in range(1, len(sems)) if sems[i] != sems[i - 1]
        )

    col1_transitions = transitions.get(1, 0)

    # If only column 1 has transitions, it's global scope
    other_has_transitions = any(
        transitions.get(c, 0) > 0 for c in courses_per_column if c != 1
    )

    if not other_has_transitions:
        scope = "global"
    elif all(
        transitions.get(c, 0) >= col1_transitions * 0.5
        for c in courses_per_column
        if c != 1
    ):
        scope = "column"
    else:
        scope = "mixed"

    logger.info(
        "Inferred semester scope: %s (transitions per column: %s)",
        scope,
        {c: transitions.get(c, 0) for c in sorted(courses_per_column)},
    )

    return scope
