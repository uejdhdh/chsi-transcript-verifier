# -*- coding: utf-8 -*-
"""
Shared pytest fixtures — synthetic word data for testing parser modules.

We use synthetic word dicts (with x0, x1, top, bottom, text, page keys)
rather than real PDFs to keep tests fast and dependency-light.
"""

from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# Helper to build word dicts
# ---------------------------------------------------------------------------


def _w(text: str, x0: float, x1: float, top: float, bottom: float, page: int = 0) -> dict:
    """Create a synthetic word dict matching pdfplumber's format."""
    return {
        "text": text,
        "x0": x0,
        "x1": x1,
        "top": top,
        "bottom": bottom,
        "page": page,
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def synthetic_words_three_column() -> list:
    """Simulate a 3-column CN transcript with semester inheritance.

    Layout:
        Col 1 (x: 50-180):  semester header + 2 courses
        Col 2 (x: 200-330): 2 courses (no header — inherited from col 1)
        Col 3 (x: 350-480): 2 courses (no header — inherited from col 2)
    """
    words = []

    # --- Col 1: Left column ---
    y = 100
    # Semester header: "2022-2023学年 第1学期"
    words.append(_w("2022-2023学年", 50, 120, y, y + 12))
    words.append(_w("第1学期", 125, 155, y, y + 12))

    y += 30
    # Course 1: 高等数学（一） 专业必修课程 85 4.0 3.5
    words.append(_w("高等数学（一）", 50, 110, y, y + 12))
    words.append(_w("专业必修课程", 115, 165, y, y + 12))
    words.append(_w("85", 168, 178, y, y + 12))
    words.append(_w("4.0", 180, 195, y, y + 12))

    y += 25
    # Course 2: 大学英语（一） 公共基础课程 92 3.0 4.0
    words.append(_w("大学英语（一）", 50, 110, y, y + 12))
    words.append(_w("公共基础课程", 115, 165, y, y + 12))
    words.append(_w("92", 168, 178, y, y + 12))
    words.append(_w("3.0", 180, 195, y, y + 12))

    # --- Col 2: Middle column ---
    y = 100
    # Course 3: 线性代数 专业必修课程 78 3.0 3.0
    words.append(_w("线性代数", 200, 250, y, y + 12))
    words.append(_w("专业必修课程", 255, 305, y, y + 12))
    words.append(_w("78", 308, 318, y, y + 12))
    words.append(_w("3.0", 320, 335, y, y + 12))

    y += 25
    # Course 4: 程序设计基础 专业必修课程 88 3.0 3.5
    words.append(_w("程序设计基础", 200, 260, y, y + 12))
    words.append(_w("专业必修课程", 265, 315, y, y + 12))
    words.append(_w("88", 318, 328, y, y + 12))
    words.append(_w("3.0", 330, 345, y, y + 12))

    # --- Col 3: Right column ---
    y = 100
    # Course 5: 体育（一） 公共基础课程 90 1.0 4.0
    words.append(_w("体育（一）", 350, 400, y, y + 12))
    words.append(_w("公共基础课程", 405, 455, y, y + 12))
    words.append(_w("90", 458, 468, y, y + 12))
    words.append(_w("1.0", 470, 485, y, y + 12))

    y += 25
    # Course 6: 军事理论 公共基础课程 85 2.0 3.5
    words.append(_w("军事理论", 350, 400, y, y + 12))
    words.append(_w("公共基础课程", 405, 455, y, y + 12))
    words.append(_w("85", 458, 468, y, y + 12))
    words.append(_w("2.0", 470, 485, y, y + 12))

    return words


@pytest.fixture
def synthetic_words_single_column() -> list:
    """Simulate a single-column transcript with two semesters."""
    words = []
    y = 100

    # Semester 1
    words.append(_w("2022-2023学年", 50, 120, y, y + 12))
    words.append(_w("第1学期", 125, 155, y, y + 12))
    y += 25
    words.append(_w("高等数学（一）", 50, 110, y, y + 12))
    words.append(_w("专业必修课程", 115, 165, y, y + 12))
    words.append(_w("85", 168, 178, y, y + 12))
    words.append(_w("4.0", 180, 195, y, y + 12))

    y += 25
    # Semester 2
    words.append(_w("2022-2023学年", 50, 120, y, y + 12))
    words.append(_w("第2学期", 125, 155, y, y + 12))
    y += 25
    words.append(_w("大学英语（一）", 50, 110, y, y + 12))
    words.append(_w("公共基础课程", 115, 165, y, y + 12))
    words.append(_w("92", 168, 178, y, y + 12))
    words.append(_w("3.0", 180, 195, y, y + 12))

    return words


@pytest.fixture
def synthetic_words_row_first() -> list:
    """Simulate a table-style (row-first) transcript.

    Each row spans all three columns with aligned y-coordinates.
    """
    words = []
    y = 100

    # Header row
    words.append(_w("课程名称", 50, 110, y, y + 14))
    words.append(_w("学分", 200, 230, y, y + 14))
    words.append(_w("成绩", 300, 330, y, y + 14))
    words.append(_w("类别", 400, 440, y, y + 14))

    y += 25
    # Row 1
    words.append(_w("高等数学（一）", 50, 120, y, y + 12))
    words.append(_w("4.0", 200, 230, y, y + 12))
    words.append(_w("85", 300, 320, y, y + 12))
    words.append(_w("专业必修课程", 400, 460, y, y + 12))

    y += 25
    # Row 2
    words.append(_w("大学英语（一）", 50, 120, y, y + 12))
    words.append(_w("3.0", 200, 230, y, y + 12))
    words.append(_w("92", 300, 320, y, y + 12))
    words.append(_w("公共基础课程", 400, 460, y, y + 12))

    y += 25
    # Row 3
    words.append(_w("线性代数", 50, 100, y, y + 12))
    words.append(_w("3.0", 200, 230, y, y + 12))
    words.append(_w("78", 300, 320, y, y + 12))
    words.append(_w("专业必修课程", 400, 460, y, y + 12))

    return words


@pytest.fixture
def synthetic_words_with_letter_grades() -> list:
    """Simulate a transcript with letter/Chinese grades (优秀, 良好, etc.)."""
    words = []
    y = 100

    words.append(_w("2023-2024学年", 50, 120, y, y + 12))
    words.append(_w("第1学期", 125, 155, y, y + 12))

    y += 25
    words.append(_w("思想政治理论", 50, 110, y, y + 12))
    words.append(_w("公共基础课程", 115, 165, y, y + 12))
    words.append(_w("优秀", 168, 188, y, y + 12))
    words.append(_w("3.0", 190, 205, y, y + 12))

    y += 25
    words.append(_w("体育（二）", 50, 100, y, y + 12))
    words.append(_w("公共基础课程", 105, 155, y, y + 12))
    words.append(_w("良好", 158, 178, y, y + 12))
    words.append(_w("1.0", 180, 195, y, y + 12))

    return words
