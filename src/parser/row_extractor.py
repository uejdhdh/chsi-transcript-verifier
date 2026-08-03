# -*- coding: utf-8 -*-
"""
Row extractor — line grouping, course-line identification, and noise filtering.

Groups pdfplumber word dicts into lines by y-coordinate, then classifies
each line as a course line, header, or noise (to be skipped).
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from src.utils import get_logger

logger = get_logger()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Default y-tolerance (points) for grouping words into lines
DEFAULT_Y_TOLERANCE = 5

# Minimum line text length to consider as a potential course line
MIN_LINE_LENGTH = 5

# Regex: line contains at least one CJK character (course name indicator)
_RE_HAS_CJK = re.compile(r"[一-鿿㐀-䶿]")

# Regex: line contains at least one digit (score/credit indicator)
_RE_HAS_DIGIT = re.compile(r"\d")

# Generic skip patterns that work across universities
GENERIC_SKIP_PATTERNS = [
    # Column header patterns (table headers)
    r"课\s*程.*成\s*绩.*学\s*分",
    r"Course\s+Title.*Score.*Credit",
    r"课程名称.*课程性质.*成绩.*学分",
    r"课程名.*成绩.*学分",
    # Page artifacts
    r"^\s*$",  # blank lines
    r"^第\s*\d+\s*页",  # "第 1 页"
    r"^Page\s+\d",
    r"^\d+\s*/\s*\d+$",  # "1 / 4"
    # Common boilerplate
    r"以下空白",
    r"End\s+of\s+Report",
    r"契契约约",
    r"Continued",
    r"续前表",
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def group_into_lines(
    words: List[dict], y_tolerance: float = DEFAULT_Y_TOLERANCE
) -> List[Tuple[float, List[dict]]]:
    """Group word dicts into lines by y-coordinate (top edge).

    Words are sorted by ``top`` (primary) and ``x0`` (secondary), then
    grouped when their ``top`` values differ by no more than ``y_tolerance``.

    Args:
        words: List of word dicts with ``top`` and ``x0`` keys.
        y_tolerance: Maximum y-difference (in points) for words to be
            considered on the same line.

    Returns:
        List of (y_coordinate, word_list) tuples sorted by y ascending.
        Each word_list is sorted left-to-right by x0.
    """
    if not words:
        return []

    # Sort by y (rounded to 1 decimal), then by x0
    sorted_words = sorted(words, key=lambda w: (round(w["top"], 1), w["x0"]))

    lines: List[Tuple[float, List[dict]]] = []
    current_line: List[dict] = []
    current_y: Optional[float] = None

    for w in sorted_words:
        wy = round(w["top"], 1)
        if current_y is None or abs(wy - current_y) <= y_tolerance:
            current_line.append(w)
            if current_y is None:
                current_y = wy
        else:
            # Sort line words left-to-right
            current_line.sort(key=lambda wd: wd["x0"])
            lines.append((current_y, current_line))
            current_line = [w]
            current_y = wy

    if current_line:
        current_line.sort(key=lambda wd: wd["x0"])
        lines.append((current_y, current_line))

    return lines


def is_course_line(line_text: str) -> bool:
    """Heuristically determine if a line contains course data.

    A course line typically contains:
    - Chinese characters (the course name)
    - One or more numeric tokens (score, credit)
    - Is not a header, page number, or boilerplate line

    Args:
        line_text: The joined text of all words on the line.

    Returns:
        True if the line appears to be a course data line.
    """
    if not line_text or len(line_text) < MIN_LINE_LENGTH:
        return False

    has_cjk = bool(_RE_HAS_CJK.search(line_text))
    has_digit = bool(_RE_HAS_DIGIT.search(line_text))

    # Course line = has CJK text + has numbers
    # Pure text lines (no numbers) are usually headers
    # Pure number lines (no CJK) are usually page numbers / metadata
    return has_cjk and has_digit


def filter_noise_lines(
    lines: List[Tuple[float, List[dict]]],
    extra_skip_patterns: Optional[List[str]] = None,
) -> List[Tuple[float, List[dict], str]]:
    """Filter out noise lines and classify remaining lines.

    Args:
        lines: Output from ``group_into_lines()``.
        extra_skip_patterns: Additional regex patterns for lines to skip
            (e.g. school-specific headers). Appended to generic patterns.

    Returns:
        List of (y, word_list, line_text) tuples for non-noise lines.
    """
    skip_regexes = [re.compile(p) for p in GENERIC_SKIP_PATTERNS]
    if extra_skip_patterns:
        skip_regexes.extend(re.compile(p) for p in extra_skip_patterns)

    filtered: List[Tuple[float, List[dict], str]] = []

    for y, words in lines:
        line_text = " ".join(w.get("text", "") for w in words).strip()

        # Check skip patterns
        should_skip = False
        for pat in skip_regexes:
            if pat.search(line_text):
                logger.debug("Skipping line (pattern '%s'): '%s'", pat.pattern, line_text[:60])
                should_skip = True
                break

        if not should_skip:
            filtered.append((y, words, line_text))

    logger.debug("Filtered %d lines → %d non-noise lines", len(lines), len(filtered))
    return filtered
