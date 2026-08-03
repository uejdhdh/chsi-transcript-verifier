# -*- coding: utf-8 -*-
"""
Field mapper — maps word positions and content to Course fields.

Uses a combination of:
1. **Position-based mapping**: which column (x-region) each word falls in.
2. **Content-based mapping**: regex patterns matching scores, credits, categories.
3. **Header-based mapping**: if the first page has column headers, they
   establish field→position correspondence.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from src.models import Course
from src.utils import get_logger

logger = get_logger()

# ---------------------------------------------------------------------------
# Default category lists
# ---------------------------------------------------------------------------

CN_CATEGORIES = [
    "专业必修课程", "专业选修课程", "公共基础课程",
    "通识选修课程", "通识基础课程", "大类基础课程",
    "新生研讨课程", "跨专业选修课程",
    # Additional common patterns
    "必修", "选修", "通识", "公共",
]

EN_CATEGORIES = [
    "Major Core", "Major Elective", "General Basic",
    "General Elective", "Major Basic", "Freshman Seminar",
]

# Letter-grade patterns (Chinese + English)
LETTER_GRADES = re.compile(
    r"^(优秀|良好|中等|及格|不及格|合格|不合格|"
    r"优|良|中|差|"
    r"A\+?|A-|B\+?|B-|C\+?|C-|D\+?|D-|F|P|NP|S|U)$"
)

# Numeric score: 0-100 (possibly with .0 or .5)
NUMERIC_SCORE = re.compile(r"^(\d{1,3})(?:\.(\d))?$")

# Credit: typically 0.5–20, may have .0 or .5
CREDIT_PATTERN = re.compile(r"^(\d+)(?:\.(\d))?$")


# ---------------------------------------------------------------------------
# FieldMapper class
# ---------------------------------------------------------------------------


class FieldMapper:
    """Maps word positions and text content to Course fields.

    Attributes:
        categories: List of known course category strings.
        header_map: Optional dict mapping field_name → column_index from
            detected table headers (e.g. {"name": 0, "credit": 1, ...}).
    """

    def __init__(
        self,
        categories: Optional[List[str]] = None,
        header_map: Optional[Dict[str, int]] = None,
        lang: str = "cn",
    ):
        """Initialize the field mapper.

        Args:
            categories: Known course category keywords. Uses defaults if None.
            header_map: Precomputed field→column mapping from header detection.
            lang: Language mode ("cn" or "en").
        """
        self.categories = categories or (
            CN_CATEGORIES if lang == "cn" else EN_CATEGORIES
        )
        self.header_map = header_map or {}
        self.lang = lang

    def map_line(
        self,
        line_words: List[dict],
        column_boundaries: List[Tuple[float, float]],
    ) -> Optional[Course]:
        """Map a line's words to a Course object.

        Strategy (in order of preference):
        1. Use header_map if available (column-index → field mapping).
        2. Use content-based heuristics (category keyword splitting).
        3. Use position-based heuristics (leftmost = name, rightmost = scores).

        Args:
            line_words: List of word dicts on a single line.
            column_boundaries: Detected column boundary tuples.

        Returns:
            A ``Course`` object if mapping succeeded, or None if the line
            doesn't appear to contain course data.
        """
        line_text = " ".join(w.get("text", "") for w in line_words)

        if not line_text or len(line_text) < 3:
            return None

        # Strategy 1: Header-based mapping
        if self.header_map:
            course = self._map_by_header(line_words, line_text)
            if course:
                return course

        # Strategy 2: Content-based (category keyword splitting)
        course = self._map_by_category(line_text)
        if course:
            return course

        # Strategy 3: Position-based fallback
        course = self._map_by_position(line_words, column_boundaries, line_text)
        return course

    def _map_by_header(
        self, line_words: List[dict], line_text: str
    ) -> Optional[Course]:
        """Map using detected header positions."""
        # Build column→word mapping
        col_words: Dict[int, str] = {}
        for w in line_words:
            xc = (w["x0"] + w["x1"]) / 2
            col_idx = _get_column_index(xc, self.header_map.get("_boundaries", []))
            if col_idx >= 0:
                existing = col_words.get(col_idx, "")
                col_words[col_idx] = (existing + " " + w["text"]).strip()

        name_idx = self.header_map.get("name")
        score_idx = self.header_map.get("score")
        credit_idx = self.header_map.get("credit")
        category_idx = self.header_map.get("category")

        name = col_words.get(name_idx, "") if name_idx is not None else ""
        if not name:
            return None

        score_raw = col_words.get(score_idx, "") if score_idx is not None else ""
        credit_raw = col_words.get(credit_idx, "") if credit_idx is not None else ""
        category = col_words.get(category_idx, "") if category_idx is not None else ""

        return Course(
            name=name.strip(),
            score=_parse_score(score_raw.strip()) if score_raw else None,
            credit=_parse_credit(credit_raw.strip()) if credit_raw else None,
            category=category.strip() or None,
            raw_text=line_text,
            confidence=0.8,
        )

    def _map_by_category(self, line_text: str) -> Optional[Course]:
        """Map by finding a known category keyword and splitting around it."""
        for cat in self.categories:
            idx = line_text.rfind(cat) if self.lang == "en" else line_text.find(cat)
            if idx < 0:
                continue

            name = line_text[:idx].strip().rstrip("*#△ ").strip()
            after = line_text[idx + len(cat):].strip()

            if not name:
                continue

            parts = after.split()
            score = None
            credit = None

            if len(parts) >= 1:
                score = _parse_score(parts[0])
            if len(parts) >= 2:
                credit = _parse_credit(parts[1])

            return Course(
                name=name,
                category=cat,
                score=score,
                credit=credit,
                raw_text=line_text,
                confidence=0.9,
            )

        return None

    def _map_by_position(
        self,
        line_words: List[dict],
        column_boundaries: List[Tuple[float, float]],
        line_text: str,
    ) -> Optional[Course]:
        """Map using position heuristics (fallback).

        Assumptions:
        - Leftmost text block = course name (has CJK characters)
        - Rightmost text blocks = score, credit (numeric)
        - Middle text block = category (matches known category list)
        """
        if not column_boundaries:
            return None

        # Group words by column
        col_texts: Dict[int, str] = {}
        for w in line_words:
            xc = (w["x0"] + w["x1"]) / 2
            for ci, (x_start, x_end) in enumerate(column_boundaries):
                if x_start <= xc < x_end:
                    existing = col_texts.get(ci, "")
                    col_texts[ci] = (existing + " " + w["text"]).strip()
                    break

        if len(col_texts) < 2:
            # Single column — try category-based approach
            return self._map_by_category(line_text)

        sorted_cols = sorted(col_texts.items())
        texts = [t for _, t in sorted_cols]

        # Find name: leftmost text with Chinese characters
        name = ""
        name_idx = -1
        for i, t in enumerate(texts):
            if re.search(r"[一-鿿]", t):
                name = t
                name_idx = i
                break

        if not name:
            return None

        # Find category: text matching known category
        category = None
        cat_idx = -1
        for i, t in enumerate(texts):
            if i == name_idx:
                continue
            if t in self.categories:
                category = t
                cat_idx = i
                break

        # Find score and credit: numeric tokens
        score = None
        credit = None
        numeric_candidates = []
        for i, t in enumerate(texts):
            if i in (name_idx, cat_idx):
                continue
            # Split multi-token text (e.g. "85 4.0")
            for token in t.split():
                if _is_numeric(token):
                    numeric_candidates.append(token)

        if numeric_candidates:
            score = _parse_score(numeric_candidates[0])
        if len(numeric_candidates) >= 2:
            credit = _parse_credit(numeric_candidates[1])

        return Course(
            name=name.strip(),
            category=category,
            score=score,
            credit=credit,
            raw_text=line_text,
            confidence=0.5,
        )


# ---------------------------------------------------------------------------
# Header row detection
# ---------------------------------------------------------------------------


def detect_header_row(
    lines: List[Tuple[float, List[dict], str]],
    lang: str = "cn",
) -> Optional[Dict[str, int]]:
    """Attempt to detect a table header row and return field→position mapping.

    Scans the first few lines for patterns like:
        "课程名称  课程性质  成绩  学分  绩点"
        "Course Title  Course Category  Score  Credit"

    Args:
        lines: Filtered lines from ``filter_noise_lines()`` (expects first
            page lines near the top).
        lang: "cn" or "en".

    Returns:
        Dict mapping field name to column index (0-based), including
        "_boundaries" key with inferred column x-boundaries, or None.
    """
    cn_header_keywords = {
        "name": ["课程名称", "课程名", "课程", "课 程", "名称"],
        "category": ["课程性质", "课程类别", "类别", "性质"],
        "score": ["成绩", "分数", "得分"],
        "credit": ["学分", "学 分"],
    }
    en_header_keywords = {
        "name": ["Course Title", "Course Name", "Course"],
        "category": ["Course Category", "Category", "Type"],
        "score": ["Score", "Grade", "Mark"],
        "credit": ["Credit", "Credits"],
    }

    keywords = cn_header_keywords if lang == "cn" else en_header_keywords

    # Only check first 5 lines
    for _, words, line_text in lines[:5]:
        matched_fields: Dict[str, int] = {}
        field_x_positions: Dict[str, float] = {}

        for field, patterns in keywords.items():
            for pat in patterns:
                if pat in line_text:
                    # Find the x-position of this keyword
                    for w in words:
                        if pat in w.get("text", ""):
                            field_x_positions[field] = w["x0"]
                            break
                    break

        if len(field_x_positions) >= 2:
            # Sort fields by x-position to assign column indices
            sorted_fields = sorted(field_x_positions.items(), key=lambda x: x[1])
            result: Dict[str, int] = {}
            x_positions = []
            for idx, (field, x_pos) in enumerate(sorted_fields):
                result[field] = idx
                x_positions.append(x_pos)

            # Compute approximate column boundaries from header positions
            boundaries: List[Tuple[float, float]] = []
            for i, xp in enumerate(x_positions):
                left = xp - 10
                if i < len(x_positions) - 1:
                    right = (xp + x_positions[i + 1]) / 2
                else:
                    right = xp + 200  # generous right bound
                boundaries.append((left, right))
            result["_boundaries"] = boundaries  # type: ignore[assignment]

            logger.info("Detected header row: %s", {k: v for k, v in result.items() if k != "_boundaries"})
            return result

    return None


# ---------------------------------------------------------------------------
# Module-level convenience
# ---------------------------------------------------------------------------


def map_fields(
    line_words: List[dict],
    column_boundaries: List[Tuple[float, float]],
    header_map: Optional[Dict[str, int]] = None,
    categories: Optional[List[str]] = None,
    lang: str = "cn",
) -> Optional[Course]:
    """Convenience wrapper around FieldMapper.map_line()."""
    mapper = FieldMapper(categories=categories, header_map=header_map, lang=lang)
    return mapper.map_line(line_words, column_boundaries)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _get_column_index(xc: float, boundaries: List[Tuple[float, float]]) -> int:
    """Get the 0-based column index for an x-center position."""
    for i, (x_start, x_end) in enumerate(boundaries):
        if x_start <= xc < x_end:
            return i
    return -1


def _is_numeric(text: str) -> bool:
    """Check if text looks like a number (integer or decimal)."""
    if not text:
        return False
    return bool(re.match(r"^\d+(\.\d+)?$", text))


def _parse_score(raw: str) -> Optional[Any]:
    """Parse a score value — numeric or letter grade.

    Args:
        raw: Raw score string.

    Returns:
        float for numeric scores, str for letter grades, or None.
    """
    if not raw:
        return None

    raw = raw.strip()

    # Check letter grades first
    if LETTER_GRADES.match(raw):
        return raw

    # Try numeric
    m = NUMERIC_SCORE.match(raw)
    if m:
        if m.group(2):
            return float(raw)
        else:
            val = float(m.group(1))
            return val

    # Check if it's a float like "85.0"
    try:
        val = float(raw)
        if 0 <= val <= 100:
            return val
    except ValueError:
        pass

    return raw  # Return as-is if unrecognized


def _parse_credit(raw: str) -> Optional[float]:
    """Parse a credit value as float.

    Args:
        raw: Raw credit string.

    Returns:
        float or None.
    """
    if not raw:
        return None

    raw = raw.strip()

    m = CREDIT_PATTERN.match(raw)
    if m:
        return float(raw)

    try:
        val = float(raw)
        if 0 < val <= 50:  # reasonable credit range
            return val
    except ValueError:
        pass

    return None
